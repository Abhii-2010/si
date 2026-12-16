"""Security guardrails, approval gates, protected paths, and Emergency STOP controller."""

from __future__ import annotations

import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any

from si_core import storage

EMERGENCY_STOP_EVENT = threading.Event()
_PROC_LOCK = threading.Lock()
_ACTIVE_PROCS: set[subprocess.Popen[Any]] = set()
_JOB_CANCEL_EVENTS: dict[str, threading.Event] = {}
_JOB_PAUSE_EVENTS: dict[str, threading.Event] = {}

_CRITICAL_DESTRUCTIVE_RE = re.compile(
    r"(\bformat\b|\bdiskpart\b|\bshutdown\b|\bRestart-Computer\b|\bStop-Computer\b|"
    r"\breg\s+delete\b|\bnet\s+user\b|\brm\s+-rf\s+/(\s|$)|\bdel\s+/s\s+/q\s+[a-z]:\\\\?(\s|$))",
    re.IGNORECASE,
)

_DESTRUCTIVE_CMD_RE = re.compile(
    r"(\brm\s+-rf?\b|\bdel\s+/|\berase\b|\brmdir\b|\bRemove-Item\b|\bformat\b|"
    r"\bdiskpart\b|\bshutdown\b|\bRestart-Computer\b|\bStop-Computer\b|"
    r"\breg\s+delete\b|\bnet\s+user\b|\btaskkill\b|\bStop-Process\b|"
    r"\bgit\s+push\b.*--force|\bgit\s+reset\s+--hard\b|\bdocker\s+system\s+prune\b|"
    r"\bdocker\s+rm\s+-f\b|\bwinget\s+uninstall\b|\bpip\s+uninstall\b)",
    re.IGNORECASE,
)

_PROTECTED_SYSTEM_PARTS = (
    "\\windows\\",
    "\\program files\\",
    "\\program files (x86)\\",
    "\\system32\\",
    "\\.ssh\\",
    "\\.gnupg\\",
    "\\.aws\\",
    "\\.git\\config",
    "\\google\\chrome\\user data\\",
    "\\microsoft\\edge\\user data\\",
)

_PROTECTED_FILE_NAMES = {
    ".env",
    ".env.local",
    ".api_token",
    "id_rsa",
    "id_ed25519",
    "si_memory.db",
    "si_memory.db-wal",
    "si_memory.db-shm",
}

_PROTECTED_EXTENSIONS = {".pem", ".key", ".pfx", ".p12"}

_SENSITIVE_BROWSER_ACTION_RE = re.compile(
    r"\b(purchase|checkout|pay|buy now|place order|confirm order|send email|publish|delete account)\b",
    re.IGNORECASE,
)

_PC_CONTROL_TOOLS = {
    "laptop_control",
    "run_laptop_mode",
    "mouse_action",
    "keyboard_action",
    "scroll_screen",
    "window_control",
    "launch_app",
    "close_app",
    "uia_action",
    "run_terminal_command",
    "fs_write",
    "fs_mkdir",
    "fs_copy_or_move",
    "fs_delete",
    "organize_folder",
    "browser_automate",
    "install_app_winget",
}


def is_pc_control_armed() -> bool:
    prefs = storage.get_preferences()
    return prefs.get("pc_control_armed", "true").lower() == "true"


def set_pc_control_armed(armed: bool) -> bool:
    storage.set_preference("pc_control_armed", "true" if armed else "false")
    storage.log_activity("safety", f"PC Control {'ARMED' if armed else 'DISARMED (Safe Mode)'}")
    return armed


def is_full_approval_enabled() -> bool:
    prefs = storage.get_preferences()
    return prefs.get("full_approval", "false").lower() == "true"


def set_full_approval(enabled: bool) -> bool:
    storage.set_preference("full_approval", "true" if enabled else "false")
    storage.log_activity("safety", f"Execution Trust: {'FULL APPROVAL (Autonomous)' if enabled else 'GUARDED (Confirm Risky Ops)'}")
    return enabled


def register_process(proc: subprocess.Popen[Any]) -> None:
    with _PROC_LOCK:
        _ACTIVE_PROCS.add(proc)


def unregister_process(proc: subprocess.Popen[Any]) -> None:
    with _PROC_LOCK:
        _ACTIVE_PROCS.discard(proc)


def get_job_cancel_event(job_id: str) -> threading.Event:
    with _PROC_LOCK:
        ev = _JOB_CANCEL_EVENTS.get(job_id)
        if ev is None:
            ev = threading.Event()
            _JOB_CANCEL_EVENTS[job_id] = ev
        return ev


def get_job_pause_event(job_id: str) -> threading.Event:
    with _PROC_LOCK:
        ev = _JOB_PAUSE_EVENTS.get(job_id)
        if ev is None:
            ev = threading.Event()
            _JOB_PAUSE_EVENTS[job_id] = ev
        return ev


def pause_job(job_id: str) -> bool:
    """Pause an active job/plan safely until resumed or cancelled."""
    if not job_id:
        return False
    get_job_pause_event(job_id).set()
    job = storage.get_job(job_id)
    if job and job["status"] in {"queued", "running"}:
        storage.update_job(job_id, status="paused")
    storage.log_activity("job_pause", f"Paused job {job_id}", "warn")
    return True


def resume_job(job_id: str) -> bool:
    """Resume a paused job/plan."""
    if not job_id:
        return False
    get_job_pause_event(job_id).clear()
    job = storage.get_job(job_id)
    if job and job["status"] == "paused":
        storage.update_job(job_id, status="running")
    storage.log_activity("job_resume", f"Resumed job {job_id}")
    return True


def is_paused(job_id: str | None = None) -> bool:
    return bool(job_id and get_job_pause_event(job_id).is_set())


def wait_while_paused(job_id: str | None = None, *, poll_sec: float = 0.2, max_wait_sec: float | None = None) -> bool:
    """Block cooperatively while job is paused; returns True if aborted while waiting, False when resumed."""
    if not job_id:
        return is_aborted(job_id)
    import time as _time

    start = _time.monotonic()
    while is_paused(job_id):
        if is_aborted(job_id):
            return True
        if max_wait_sec is not None and (_time.monotonic() - start) >= max_wait_sec:
            return False
        _time.sleep(max(0.05, min(float(poll_sec), 1.0)))
    return is_aborted(job_id)


def cancel_job(job_id: str) -> bool:
    ev = get_job_cancel_event(job_id)
    ev.set()
    get_job_pause_event(job_id).clear()
    job = storage.get_job(job_id)
    if job and job["status"] in {"queued", "running", "paused", "waiting_approval"}:
        storage.update_job(job_id, status="cancelled", error_text="Cancelled by user")
        storage.log_activity("job_cancel", f"Cancelled job {job_id}: {job['title']}", "warn")
        return True
    return False


def is_aborted(job_id: str | None = None) -> bool:
    if EMERGENCY_STOP_EVENT.is_set():
        return True
    if job_id and get_job_cancel_event(job_id).is_set():
        return True
    return False


def trigger_emergency_stop() -> dict[str, Any]:
    """Immediately halt active execution loops, terminate child processes, and mark running jobs cancelled."""
    EMERGENCY_STOP_EVENT.set()
    killed = 0
    with _PROC_LOCK:
        for ev in _JOB_CANCEL_EVENTS.values():
            ev.set()
        for pev in _JOB_PAUSE_EVENTS.values():
            pev.clear()
        for proc in list(_ACTIVE_PROCS):
            try:
                proc.kill()
                killed += 1
            except Exception:
                pass
        _ACTIVE_PROCS.clear()

    cancelled_jobs = 0
    for job in storage.list_jobs(limit=30):
        if job["status"] in {"queued", "running", "waiting_approval"}:
            storage.update_job(job["id"], status="cancelled", error_text="Emergency STOP triggered")
            cancelled_jobs += 1

    storage.log_activity("EMERGENCY_STOP", f"Halted {cancelled_jobs} jobs and {killed} processes", "warn")
    return {"stopped": True, "killed_processes": killed, "cancelled_jobs": cancelled_jobs}


def clear_emergency_stop() -> None:
    EMERGENCY_STOP_EVENT.clear()


def is_protected_path(target: Path) -> bool:
    resolved = str(target.resolve()).lower()
    if any(part in resolved for part in _PROTECTED_SYSTEM_PARTS):
        return True
    if target.name.lower() in _PROTECTED_FILE_NAMES:
        return True
    if target.suffix.lower() in _PROTECTED_EXTENSIONS:
        return True
    return False


def assess_tool_call(tool_name: str, args: dict[str, Any]) -> tuple[str, str]:
    """Return (decision, reason) where decision is 'allow', 'block', or 'require_approval'."""
    if tool_name in _PC_CONTROL_TOOLS and not is_pc_control_armed():
        return (
            "block",
            "PC Control is currently disarmed (Safe Read-Only Mode). Enable PC Control in the top HUD bar to execute desktop, file-write, or terminal actions.",
        )

    if tool_name in {"fs_write", "fs_copy_or_move", "fs_delete"}:
        for key in ("path", "dst", "src"):
            val = args.get(key)
            if val:
                p = Path(os.path.expandvars(str(val))).expanduser()
                if is_protected_path(p):
                    return ("block", f"Access denied: '{p}' is a protected system or credential path.")

    # Mandatory security gates that NEVER auto-approve, even when full_approval=True
    if tool_name == "laptop_control":
        act = str(args.get("action", "")).strip().lower()
        if act in {"sleep_laptop", "restart_laptop", "shutdown_laptop"}:
            return ("require_approval", f"Confirm irreversible/disruptive power action '{act}' on your laptop.")

    if tool_name == "fs_delete":
        return ("require_approval", f"Confirm permanent deletion of '{args.get('path', '')}'.")

    if tool_name == "browser_automate":
        raw_steps = str(args.get("steps_json", "")) + " " + str(args.get("url", ""))
        if _SENSITIVE_BROWSER_ACTION_RE.search(raw_steps):
            return ("require_approval", "Browser workflow involves an external message, transaction, purchase, or publication.")

    if tool_name == "run_terminal_command":
        cmd = str(args.get("command", ""))
        if _CRITICAL_DESTRUCTIVE_RE.search(cmd) or _DESTRUCTIVE_CMD_RE.search(cmd):
            return ("require_approval", f"Destructive or system-modifying command requires confirmation: `{cmd}`")
        return ("allow", "")

    if tool_name == "install_app_winget":
        return ("require_approval", f"Confirm installing package '{args.get('package_id_or_name', '')}' via winget.")

    # Non-destructive routine controls may proceed when full_approval is active
    full_trust = is_full_approval_enabled()
    if full_trust:
        return ("allow", "")

    if tool_name == "close_app":
        return ("require_approval", f"Confirm closing application '{args.get('process_name', '')}' (unsaved work could be lost).")

    if tool_name == "organize_folder" and not bool(args.get("dry_run", True)):
        return ("require_approval", f"Confirm moving and organizing files inside '{args.get('folder_path', '')}'.")

    return ("allow", "")
