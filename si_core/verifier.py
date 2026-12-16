"""Post-Action Verification Engine — verifies actual desktop, file, model, and browser outcomes."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import psutil
import pygetwindow as gw

from si_core import router, storage, tools_files_dev


def _verify_launch_app(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["launch_returned_error"], "evidence": result.get("error", "Launch failed")}

    checks: list[str] = []
    pid = result.get("pid")
    launched = str(result.get("launched") or args.get("app_name_or_path") or "").strip()
    pid_alive = False
    window_title = ""

    # Brief poll (up to 0.7s) allowing Windows GUI apps to initialize their window/process
    deadline = time.time() + 0.7
    while time.time() < deadline:
        if pid:
            try:
                p = psutil.Process(int(pid))
                if p.is_running() and p.status() != psutil.STATUS_ZOMBIE:
                    pid_alive = True
            except Exception:
                pass
        try:
            key = launched.lower().replace(".exe", "").strip()
            for w in gw.getAllWindows():
                title = (w.title or "").strip()
                if title and key and (key in title.lower() or any(tok in title.lower() for tok in key.split() if len(tok) > 2)):
                    window_title = title
                    break
        except Exception:
            pass
        if pid_alive or window_title:
            break
        time.sleep(0.15)

    # Secondary check by process name if AppX/explorer launched without matching window title
    proc_match = False
    if not pid_alive:
        key = launched.lower().replace(".exe", "").strip()
        for p in psutil.process_iter(["name"]):
            try:
                nm = (p.info.get("name") or "").lower()
                if key and (key in nm or nm.replace(".exe", "") in key):
                    proc_match = True
                    break
            except Exception:
                continue

    if pid_alive:
        checks.append(f"pid_alive:{pid}")
    if proc_match:
        checks.append("process_running")
    if window_title:
        checks.append(f"window_found:{window_title[:60]}")

    verified = bool(pid_alive or proc_match or window_title)
    return {
        "verified": verified,
        "checks": checks or ["no_process_or_window_detected"],
        "evidence": ", ".join(checks) if checks else f"Launched '{launched}' but no live process or window matched after poll.",
    }


def _verify_fs_write(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["write_failed"], "evidence": result.get("error", "Write failed")}
    raw_path = result.get("path") or args.get("path", "")
    target = tools_files_dev._resolve_user_path(str(raw_path))
    if not target.exists() or not target.is_file():
        return {"verified": False, "checks": ["file_missing"], "evidence": f"File missing after write: {target}"}

    size = target.stat().st_size
    expected_content = str(args.get("content", ""))
    checks = [f"exists:{target.name}", f"bytes:{size}"]
    if expected_content and not bool(args.get("append", False)) and size <= 512_000:
        actual = target.read_text(encoding="utf-8", errors="replace")
        if actual != expected_content:
            return {"verified": False, "checks": ["content_mismatch"], "evidence": f"Written content mismatch in {target}"}
        checks.append("content_matched")
    return {"verified": True, "checks": checks, "evidence": f"Verified {target} ({size} bytes)"}


def _verify_fs_copy_or_move(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["transfer_failed"], "evidence": result.get("error", "Move/copy failed")}
    mode = str(result.get("mode") or args.get("mode", "move")).strip().lower()
    src = tools_files_dev._resolve_user_path(str(result.get("src") or args.get("src", "")))
    dst = tools_files_dev._resolve_user_path(str(result.get("dst") or args.get("dst", "")))

    if not dst.exists():
        return {"verified": False, "checks": ["dst_missing"], "evidence": f"Destination does not exist: {dst}"}
    checks = [f"dst_exists:{dst.name}"]
    if mode == "move":
        if src.exists():
            return {"verified": False, "checks": ["src_still_exists"], "evidence": f"Move incomplete, source still present: {src}"}
        checks.append("src_removed")
    else:
        if not src.exists():
            return {"verified": False, "checks": ["src_missing_after_copy"], "evidence": f"Copy check failed, source missing: {src}"}
        checks.append("src_preserved")
    return {"verified": True, "checks": checks, "evidence": f"Verified {mode}: {', '.join(checks)}"}


def _verify_fs_mkdir(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["mkdir_failed"], "evidence": result.get("error", "Mkdir failed")}
    target = tools_files_dev._resolve_user_path(str(result.get("path") or args.get("path", "")))
    ok = target.exists() and target.is_dir()
    return {
        "verified": ok,
        "checks": ["dir_exists" if ok else "dir_missing"],
        "evidence": f"Directory verified at {target}" if ok else f"Directory missing: {target}",
    }


def _verify_fs_delete(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["delete_failed"], "evidence": result.get("error", "Delete failed")}
    target = tools_files_dev._resolve_user_path(str(result.get("deleted") or args.get("path", "")))
    ok = not target.exists()
    return {
        "verified": ok,
        "checks": ["path_removed" if ok else "path_still_exists"],
        "evidence": f"Verified removal of {target}" if ok else f"Path still exists after delete: {target}",
    }


def _verify_switch_model(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["switch_failed"], "evidence": result.get("error", "Model switch failed")}
    expected_sel = result.get("selected_model", "")
    actual_env = os.getenv("SI_MODEL", "")
    prefs = storage.get_preferences()
    plan = router.build_execution_plan("status check", preferred_model=expected_sel)
    primary = plan["targets"][0] if plan["targets"] else {"provider": "offline", "model": "offline"}
    matched = actual_env == expected_sel
    checks = [f"env_si_model:{actual_env}", f"active:{primary['provider']}:{primary['model']}"]
    return {
        "verified": matched,
        "checks": checks,
        "evidence": f"Active provider={primary['provider']} model={primary['model']} (pref={prefs.get('preferred_provider')})",
    }


def _verify_browser_automate(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["browser_failed"], "evidence": result.get("error", "Browser automation failed")}
    url = str(result.get("url") or "")
    title = str(result.get("title") or "")
    content = str(result.get("content") or "")
    shot_url = str(result.get("screenshot_url") or "")
    shot_ok = False
    if shot_url:
        shot_name = Path(shot_url).name
        shot_ok = (storage.SCREENSHOTS_DIR / shot_name).exists()
    checks = []
    if url.startswith(("http://", "https://")):
        checks.append(f"url:{url[:60]}")
    if title or content:
        checks.append("page_state_captured")
    if shot_ok:
        checks.append("screenshot_saved")
    verified = bool(url and (title or content))
    return {
        "verified": verified,
        "checks": checks or ["missing_page_state"],
        "evidence": f"Page '{title[:40]}' at {url[:60]} ({len(content)} chars extracted)",
    }


def _verify_uia_action(args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        return {"verified": False, "checks": ["uia_action_failed"], "evidence": result.get("error", "UIA action failed")}
    method = str(result.get("method") or "uia")
    changed = bool(result.get("state_changed"))
    changes = list(result.get("changes") or [])
    el_name = str((result.get("element") or {}).get("name") or args.get("name") or args.get("automation_id") or "")
    checks = [f"method:{method}", *changes]
    return {
        "verified": changed,
        "checks": checks,
        "evidence": f"UIA {result.get('action', '')} on '{el_name[:40]}' via {method} ({', '.join(changes) if changes else 'no state diff detected'})",
    }


def verify_tool_outcome(tool_name: str, args: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """Verify real-world postconditions after consequential tool execution."""
    if not isinstance(result, dict):
        return {"verified": False, "checks": ["non_dict_result"], "evidence": str(result)[:160]}
    if result.get("pending_approval") or result.get("blocked"):
        return {"verified": False, "checks": ["gated"], "evidence": result.get("reason") or result.get("error", "Blocked")}

    if tool_name == "launch_app":
        return _verify_launch_app(args, result)
    if tool_name == "fs_write":
        return _verify_fs_write(args, result)
    if tool_name == "fs_copy_or_move":
        return _verify_fs_copy_or_move(args, result)
    if tool_name == "fs_mkdir":
        return _verify_fs_mkdir(args, result)
    if tool_name == "fs_delete":
        return _verify_fs_delete(args, result)
    if tool_name == "switch_model":
        return _verify_switch_model(args, result)
    if tool_name == "browser_automate":
        return _verify_browser_automate(args, result)
    if tool_name == "uia_action":
        return _verify_uia_action(args, result)

    ok = result.get("ok", True) is not False
    if tool_name == "run_terminal_command":
        ec = result.get("exit_code")
        return {
            "verified": bool(ok and ec == 0),
            "checks": [f"exit_code:{ec}"],
            "evidence": f"Terminal exit_code={ec} in {result.get('cwd', '.')}",
        }
    return {
        "verified": ok,
        "checks": ["tool_ok_true" if ok else "tool_ok_false"],
        "evidence": "Verified ok=True" if ok else str(result.get("error", "Execution failed")),
    }
