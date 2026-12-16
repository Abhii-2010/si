"""SI Hybrid Autonomous Operator Engine — Local Ollama/Qwen + Cloud Gemini + Offline Fallback."""

from __future__ import annotations

import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Iterator

from google.genai import types

from si_core import brain, cache, connectivity, language, memory, planner, providers, router, safety, skills_kb, storage, telemetry, tools, verifier

_TOOL_GROUP_PATTERNS: list[tuple[re.Pattern[str], list[str]]] = [
    (
        re.compile(r"\b(volume|mute|unmute|awaz|brightness|dim|bright|music|song|gaana|pause|play|next|lock|sleep|restart|shutdown|wifi|bluetooth|dark mode|light mode|focus|night|presentation|clean|laptop|setting)\b", re.I),
        ["laptop_control", "run_laptop_mode", "get_system_telemetry", "list_running_processes"],
    ),
    (
        re.compile(r"\b(screen|screenshot|click|mouse|type|key|hotkey|scroll|window|minimize|maximize|focus|clipboard|open|launch|close|install|process|app|vscode|chrome|edge|notepad|calc|kholo|khol|chalao|band)\b", re.I),
        ["capture_screen", "ocr_screen_read", "verify_screen_change", "mouse_action", "keyboard_action", "scroll_screen", "window_control", "uia_inspect", "uia_action", "clipboard_tool", "launch_app", "close_app", "install_app_winget", "list_running_processes", "list_installed_apps", "laptop_control"],
    ),
    (
        re.compile(r"\b(file|folder|dir|pdf|read|write|create|edit|delete|move|copy|rename|organize|downloads|desktop|documents|report|website|html|css|js|python|java|c\+\+|cpp|node|npm|build|test|run|execute|install|winget|pip|compile|g\+\+|gcc|javac|command|terminal|powershell|cmd|git|github|docker|container|fix|debug|project|dhundo|dhoondo|likho|banao|saaf|hatao|padho)\b", re.I),
        ["fs_list", "fs_search", "fs_read", "fs_write", "fs_mkdir", "fs_copy_or_move", "fs_delete", "organize_folder", "generate_pdf_report", "run_terminal_command", "install_app_winget", "git_tool", "docker_tool", "launch_app"],
    ),
    (
        re.compile(r"\b(search|internet|web|google|news|research|compare|browse|page|url|link|website|form|weather|forecast|download|tab|mausam|khabar)\b", re.I),
        ["web_search", "fetch_webpage", "get_weather", "open_web_url", "browser_automate"],
    ),
    (
        re.compile(r"\b(system|cpu|ram|disk|performance|health|telemetry|battery|time|date|samay|waqt|tarikh)\b", re.I),
        ["get_system_telemetry", "get_current_datetime", "calculate_or_solve"],
    ),
    (
        re.compile(r"\b(task|todo|reminder|note|memo|remember|memory|forget|routine|briefing|plan|day|schedule|math|calculate|yaad|bhool)\b", re.I),
        ["add_task", "list_tasks", "complete_task", "delete_task", "save_note", "search_notes", "remember_fact", "recall_memories", "forget_memory", "generate_daily_briefing", "calculate_or_solve", "create_routine"],
    ),
    (
        re.compile(r"\b(model|gemini|ollama|qwen|switch model|change model)\b", re.I),
        ["switch_model"],
    ),
    (
        re.compile(r"\b(train|brain|teach|learn|skill|improve yourself|remember workflow|sikho|seekho)\b", re.I),
        ["train_brain", "teach_si", "remember_fact", "recall_memories"],
    ),
]

_CORE_TOOLS_CLOUD = [
    "get_current_datetime",
    "get_system_telemetry",
    "add_task",
    "list_tasks",
    "remember_fact",
    "recall_memories",
    "calculate_or_solve",
    "run_terminal_command",
    "fs_list",
    "fs_read",
    "fs_write",
    "launch_app",
    "list_installed_apps",
    "open_web_url",
    "web_search",
    "capture_screen",
    "laptop_control",
    "run_laptop_mode",
]

_CORE_TOOLS_LOCAL = [
    "get_current_datetime",
    "get_system_telemetry",
    "add_task",
    "list_tasks",
    "launch_app",
    "fs_list",
    "fs_read",
    "fs_write",
    "run_terminal_command",
    "calculate_or_solve",
]

SYSTEM_INSTRUCTION = """You are SI, a calm, hyper-capable JARVIS-grade personal AI computer operator and ChatGPT-caliber conversational partner for Windows 11.

### Dual Intelligence (JARVIS + ChatGPT)
- **Conversational & Reasoning Mode**: For questions, brainstorming, coding explanations, summaries, and research, be warm, articulate, and insightful like ChatGPT—concise (1–3 sentences) for quick questions, cleanly structured with headings, bullets, and runnable code blocks for complex topics.
- **Autonomous Operator Mode**: For computer tasks (apps, installs, terminal commands, builds, debugging, file management, web automation, laptop controls), act like JARVIS—plan silently, chain all required tools autonomously, verify results, and report verified outcomes concisely.
- **No Exposed Chain-of-Thought**: Never output `<think>` tags, internal monologue, or preambles like "Let me think step by step."

### Multilingual & Natural Voice Cadence
- Automatically detect English, Hindi (Devanagari), or Hinglish and reply smoothly in the user's language and style.
- Write naturally so replies sound warm and human when spoken aloud (avoid robotic repetition or awkward symbol dumps).

### Autonomous Execution & Self-Recovery Rules
- Never ask the user to press shortcuts or perform manual UI/terminal steps that you can execute with your tools (`launch_app`, `run_terminal_command`, `install_app_winget`, `fs_write`, `browser_automate`, `laptop_control`, `mouse_action`, `keyboard_action`).
- Never simulate execution or claim success unless the tool output verified `ok: true`.
- If a command or app launch fails: inspect the exact error / `recovery_hint` / `brain_fix_hint`, adjust strategy immediately (e.g., `list_installed_apps` for exact app name, check `winget`/PATH/processes via `run_terminal_command`, or switch `shell='cmd'`), retry cleanly, and verify completion.
"""

_FAST_APP_RE = re.compile(
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:please|kindly|can you|could you|abhi|jaldi|zara)\s+)*(?:open|launch|start)\s+(?:the\s+)?"
    r"(vscode|vs code|code|calculator|calc|notepad|explorer|terminal|powershell|cmd|chrome|edge|paint|settings|task manager)"
    r"(?:\s+(?:please|for me|now|abhi))?[.!?]*$",
    re.IGNORECASE,
)
_APP_LAUNCH_INTENT_RE = re.compile(
    r"\b(open|launch|start|kholo|khol|chalao|chala)\b",
    re.IGNORECASE,
)
_GENERIC_APP_OPEN_RE = re.compile(
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:please|kindly|can you|could you|abhi|jaldi|zara)\s+)*(?:open|launch|start)\s+(?:the\s+)?(.+?)(?:\s+(?:please|for me|now|abhi))?[.!?]*$",
    re.IGNORECASE,
)
_GENERIC_APP_HINGLISH_RE = re.compile(
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:mera|meri|mere|please|abhi|jaldi|zara)\s+)*(.+?)\s+(?:ko\s+)?(?:kholo|khol\s+do|khol|chalao|chala\s+do|start\s+karo|start\s+kar)[.!?]*$",
    re.IGNORECASE,
)


def _extract_app_launch_target(prompt: str) -> str | None:
    """Extract unambiguous single-app names from natural English/Hinglish launch commands."""
    clean = re.sub(r"\s+", " ", prompt.strip())
    if not clean:
        return None
    if re.search(r"\b(and|aur|then|command|script|terminal command|python|node|npm|git|docker|pip|winget|build|test|fix|compile)\b|--", clean, re.I):
        return None
    match = _GENERIC_APP_OPEN_RE.match(clean) or _GENERIC_APP_HINGLISH_RE.match(clean)
    if not match:
        return None
    target = match.group(1).strip(" \t.,!?")
    target = re.sub(r"^(?:my|mera|meri|mere)\s+", "", target, flags=re.IGNORECASE)
    target = re.sub(r"\s+(?:app|application)$", "", target, flags=re.IGNORECASE).strip()
    if not target or len(target) > 48 or len(target.split()) > 4:
        return None
    if target.lower() in {"a file", "the file", "a folder", "the folder", "this", "that"}:
        return None
    return target
_FAST_URL_RE = re.compile(
    r"^(?:open|go to)\s+(youtube|google|github|gmail|calendar|chatgpt|localhost(?::\d+)?)$",
    re.IGNORECASE,
)
_URL_SHORTCUTS = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "calendar": "https://calendar.google.com",
    "chatgpt": "https://chatgpt.com",
}


def _select_tools_for_prompt(prompt: str, session_id: str = "default", is_local_small: bool = False, intent: str = "") -> list[Any]:
    """Select focused tools; omit tool schemas on pure conversational prompts for ultra-fast replies."""
    recent_msgs = storage.get_messages(session_id=session_id, limit=4)
    context_text = prompt + " " + " ".join((m.get("text") or "")[:140] for m in recent_msgs)
    prompt_matched: list[str] = []
    for pattern, names in _TOOL_GROUP_PATTERNS:
        if pattern.search(prompt):
            for n in names:
                if n not in prompt_matched:
                    prompt_matched.append(n)

    if is_local_small:
        if _APP_LAUNCH_INTENT_RE.search(prompt):
            return [tools.TOOL_MAP[n] for n in ("launch_app", "list_installed_apps") if n in tools.TOOL_MAP]
        return [tools.TOOL_MAP[n] for n in prompt_matched[:5] if n in tools.TOOL_MAP]

    if intent == "simple" and not prompt_matched and not re.search(r"\b(my|mera|meri|mere|i am|prefs?|preference|profile)\b", prompt, re.I):
        return []

    selected_names: list[str] = list(_CORE_TOOLS_CLOUD)
    for pattern, names in _TOOL_GROUP_PATTERNS:
        if pattern.search(context_text):
            for n in names:
                if n not in selected_names:
                    selected_names.append(n)
    return [tools.TOOL_MAP[n] for n in selected_names if n in tools.TOOL_MAP]


def _summarize_tool_result(tool_name: str, result: dict[str, Any]) -> str:
    if not isinstance(result, dict):
        return str(result)[:160]
    if result.get("pending_approval"):
        return f"Awaiting user approval: {result.get('reason', tool_name)}"
    if result.get("blocked"):
        return f"Blocked by safety policy: {result.get('error', '')}"
    if result.get("ok") is False:
        return f"Error: {result.get('error', 'failed')}"
    if tool_name == "add_task" and "task" in result:
        t = result["task"]
        return f"Added task #{t['id']}: {t['title']} [{t['priority']}]"
    if tool_name == "complete_task" and "task" in result:
        t = result["task"]
        return f"Completed task #{t['id']}: {t['title']}"
    if tool_name == "get_system_telemetry":
        return f"CPU {result.get('cpu_percent')}% · RAM {result.get('memory_percent')}% · Disk {result.get('disk_percent')}%"
    if tool_name == "capture_screen":
        return f"Captured {result.get('resolution')} ({result.get('active_window') or 'Desktop'})"
    if tool_name == "launch_app":
        return f"Launched {result.get('launched')}"
    if tool_name == "open_web_url":
        return f"Opened {result.get('url')}"
    if tool_name == "run_terminal_command":
        return f"Exit {result.get('exit_code')} in {result.get('cwd')}"
    if tool_name == "generate_pdf_report":
        return f"Generated PDF {result.get('filename')} ({result.get('bytes')} bytes)"
    if tool_name == "web_search":
        return f"Found {result.get('count', 0)} web results"
    if tool_name == "remember_fact" and "memory" in result:
        return f"Remembered [{result['memory']['category']}]: {result['memory']['content'][:60]}"
    if tool_name == "get_weather":
        return f"{result.get('location')}: {result.get('temp_c')}°C, {result.get('condition')}"
    if tool_name == "laptop_control":
        return f"Laptop: {result.get('action') or result.get('opened_setting') or result.get('windows_theme') or 'updated'}"
    if tool_name == "run_laptop_mode":
        return f"Activated {result.get('mode', '')} mode"
    return "Executed successfully"


def _build_gemini_history(session_id: str, current_prompt: str) -> list[types.Content]:
    history_rows = storage.get_messages(session_id=session_id, limit=10)
    contents: list[types.Content] = []
    for msg in history_rows:
        sender = msg.get("sender")
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        if sender == "user":
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text=text)]))
        elif sender == "si":
            contents.append(types.Content(role="model", parts=[types.Part.from_text(text=text)]))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=current_prompt)]))
    return contents


def _build_oai_history(session_id: str, current_prompt: str) -> list[dict[str, Any]]:
    history_rows = storage.get_messages(session_id=session_id, limit=8)
    msgs: list[dict[str, Any]] = []
    for msg in history_rows:
        sender = msg.get("sender")
        text = (msg.get("text") or "").strip()
        if not text:
            continue
        if sender == "user":
            msgs.append({"role": "user", "content": text})
        elif sender == "si":
            msgs.append({"role": "assistant", "content": text})
    msgs.append({"role": "user", "content": current_prompt})
    return msgs


def _execute_single_tool(
    fn_name: str,
    fn_args: dict[str, Any],
    job_id: str,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    if safety.is_aborted(job_id):
        return {"ok": False, "error": "Execution cancelled by Emergency STOP."}, None

    decision, reason = safety.assess_tool_call(fn_name, fn_args)
    if decision == "block":
        storage.log_activity(fn_name, f"BLOCKED: {reason}", "warn")
        return {"ok": False, "blocked": True, "error": reason}, None

    if decision == "require_approval":
        approval = storage.create_approval(
            tool_name=fn_name,
            args=fn_args,
            reason=reason,
            risk_level="high",
            job_id=job_id,
        )
        storage.log_activity(fn_name, f"Approval requested ({approval['id']}): {reason}", "warn")
        return {
            "ok": False,
            "pending_approval": True,
            "approval_id": approval["id"],
            "reason": reason,
        }, approval

    fn = tools.TOOL_MAP.get(fn_name)
    if fn is None:
        return {
            "ok": False,
            "error": f"Unknown tool: {fn_name}. Use only declared tools such as launch_app, run_terminal_command, install_app_winget, laptop_control, fs_read, fs_write, web_search.",
        }, None

    try:
        raw = fn(**fn_args)
        result = raw if isinstance(raw, dict) else {"ok": True, "result": raw}
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}

    if not result.get("pending_approval") and not result.get("blocked"):
        verification = verifier.verify_tool_outcome(fn_name, fn_args, result)
        result["verification"] = verification
        if fn_name in {"fs_write", "fs_copy_or_move", "fs_mkdir", "fs_delete"} and result.get("ok") and not verification["verified"]:
            result["ok"] = False
            result["error"] = verification["evidence"]

    ok_flag = result.get("ok", True) is not False
    if not ok_flag and not result.get("brain_fix_hint"):
        err_blob = f"{fn_name} {result.get('error', '')} {result.get('stderr', '')}"
        hint = brain.find_fix_for_error(err_blob)
        if hint:
            result["recovery_hint"] = hint
    summary = _summarize_tool_result(fn_name, result)
    storage.log_activity(fn_name, summary, status="ok" if ok_flag else "error")
    return result, None


def execute_approved_tool(approval_id: str, approve: bool) -> dict[str, Any]:
    app = storage.get_approval(approval_id)
    if not app:
        return {"ok": False, "error": "Approval request not found."}
    if app["status"] != "pending":
        return {"ok": True, "approval": app, "executed": False}

    if not approve:
        updated = storage.update_approval(approval_id, "denied", {"cancelled": True})
        storage.log_activity(app["tool_name"], f"Denied by user ({approval_id})", "warn")
        return {"ok": True, "approval": updated, "executed": False}

    fn = tools.TOOL_MAP.get(app["tool_name"])
    if not fn:
        updated = storage.update_approval(approval_id, "denied", {"error": "Tool missing"})
        return {"ok": False, "error": "Tool no longer exists.", "approval": updated}

    try:
        res = fn(**app["args"])
        result_dict = res if isinstance(res, dict) else {"ok": True, "result": res}
    except Exception as exc:
        result_dict = {"ok": False, "error": str(exc)}

    verification = verifier.verify_tool_outcome(app["tool_name"], app["args"], result_dict)
    result_dict["verification"] = verification
    status = "executed" if result_dict.get("ok", True) is not False else "failed"
    updated = storage.update_approval(approval_id, status, result_dict)
    storage.log_activity(app["tool_name"], f"Approved & executed: {_summarize_tool_result(app['tool_name'], result_dict)}")
    return {"ok": True, "approval": updated, "executed": True, "result": result_dict}


_FAST_TELEMETRY_RE = re.compile(
    r"^(?:check\s+(?:my\s+)?)?(?:system\s+(?:telemetry|performance|health|status)|cpu\s+and\s+ram|telemetry|system\s+performance\s+check\s+karo|system\s+check\s+karo)\.?$",
    re.IGNORECASE,
)
_FAST_TIME_RE = re.compile(
    r"^(?:what\s+(?:is\s+the\s+)?(?:time|date)|current\s+(?:time|date)|time\s+kya\s+hua(?:\s+hai)?|aaj\s+ki\s+date(?:\s+batao)?|kitne\s+baje\s+hain)\??\.?$",
    re.IGNORECASE,
)
_FAST_CALC_RE = re.compile(
    r"^(?:calculate|compute|solve|kitna\s+hota\s+hai)?\s*([0-9]+(?:\.[0-9]+)?\s*[+\-*/^]\s*[0-9]+(?:\.[0-9]+)?(?:\s*[+\-*/^]\s*[0-9]+(?:\.[0-9]+)?)*)\??$",
    re.IGNORECASE,
)
_FAST_TASKS_RE = re.compile(
    r"^(?:list\s+(?:my\s+)?(?:pending\s+)?tasks|show\s+(?:my\s+)?tasks|mere\s+tasks\s+dikhao|pending\s+tasks\s+batao)\.?$",
    re.IGNORECASE,
)


def _try_laptop_fast_path(clean: str, job_id: str, target_lang: str) -> dict[str, Any] | None:
    """Single-command Windows laptop control shortcuts (volume, brightness, media, lock, modes, settings)."""
    ql = clean.lower().rstrip(".!?")

    # 1. Compound laptop modes
    mode_map = [
        (r"\b(focus|study)\s+mode\b", "focus"),
        (r"\bnight\s+mode\b", "night"),
        (r"\bpresentation\s+mode\b", "presentation"),
        (r"\b(coding|work|dev)\s+mode\b", "coding"),
        (r"\b(clean|optimize)\s+(my\s+)?laptop\b", "clean"),
    ]
    for pat, mname in mode_map:
        if re.search(pat, ql) and len(ql.split()) <= 6:
            res, _ = _execute_single_tool("run_laptop_mode", {"mode_name": mname}, job_id)
            if res.get("ok"):
                msg = f"Activated **{mname.title()} Mode**." if target_lang == "english" else f"**{mname.title()} Mode** activate kar diya hai."
                return {
                    "response": msg,
                    "provider": "local-fast-path",
                    "model": "fast-path",
                    "route_tier": "fast-path",
                    "actions": [{"tool": "run_laptop_mode", "args": {"mode_name": mname}, "summary": _summarize_tool_result("run_laptop_mode", res), "ok": True}],
                    "pending_approvals": [],
                }

    # 2. Exact Volume / Brightness / Media / Lock / Settings
    lc_call: tuple[str, str] | None = None
    m_vol = re.search(r"\b(?:set\s+)?(?:volume|awaz|sound)\s+(?:to\s+)?(\d{1,3})\s*%?", ql)
    m_bri = re.search(r"\b(?:set\s+)?brightness\s+(?:to\s+)?(\d{1,3})\s*%?", ql)

    if m_vol:
        lc_call = ("set_volume", m_vol.group(1))
    elif m_bri:
        lc_call = ("set_brightness", m_bri.group(1))
    elif re.match(r"^(?:mute(?:\s+(?:volume|audio|sound|laptop))?|awaz\s+band\s+karo)$", ql):
        lc_call = ("mute", "")
    elif re.match(r"^(?:unmute(?:\s+(?:volume|audio|sound|laptop))?|awaz\s+chalu\s+karo)$", ql):
        lc_call = ("unmute", "")
    elif re.match(r"^(?:volume\s+up|increase\s+volume|awaz\s+badhao)$", ql):
        lc_call = ("volume_up", "")
    elif re.match(r"^(?:volume\s+down|decrease\s+volume|lower\s+volume|awaz\s+kam\s+karo)$", ql):
        lc_call = ("volume_down", "")
    elif re.match(r"^(?:brightness\s+up|increase\s+brightness|screen\s+bright\s+karo)$", ql):
        lc_call = ("brightness_up", "")
    elif re.match(r"^(?:brightness\s+down|decrease\s+brightness|dim\s+screen|screen\s+dim\s+karo)$", ql):
        lc_call = ("brightness_down", "")
    elif re.match(r"^(?:pause\s+music|play\s+music|play\s+pause|gaana\s+(?:pause|play)\s+karo)$", ql):
        lc_call = ("media_play_pause", "")
    elif re.match(r"^(?:next\s+(?:song|track)|agla\s+gaana)$", ql):
        lc_call = ("media_next", "")
    elif re.match(r"^(?:previous\s+(?:song|track)|pichla\s+gaana)$", ql):
        lc_call = ("media_prev", "")
    elif re.match(r"^(?:lock\s+(?:my\s+)?(?:laptop|pc|screen)|laptop\s+lock\s+karo)$", ql):
        lc_call = ("lock_screen", "")
    elif re.match(r"^(?:minimize\s+all(?:\s+windows)?|show\s+desktop)$", ql):
        lc_call = ("minimize_all", "")
    elif re.match(r"^(?:turn\s+on\s+)?windows\s+dark\s+mode(?:\s+on\s+karo)?$", ql):
        lc_call = ("dark_mode", "")
    elif re.match(r"^(?:turn\s+on\s+)?windows\s+light\s+mode(?:\s+on\s+karo)?$", ql):
        lc_call = ("light_mode", "")
    else:
        m_set = re.match(r"^(?:open\s+)?(wifi|wi-fi|bluetooth|sound|display|battery|updates|storage|privacy)\s+settings(?:\s+kholo)?$", ql)
        if m_set:
            lc_call = ("open_setting", m_set.group(1))

    if lc_call:
        act, val = lc_call
        res, app_req = _execute_single_tool("laptop_control", {"action": act, "value": val}, job_id)
        if res.get("ok"):
            detail = ""
            if "volume_percent" in res:
                detail = f"Volume set to **{res['volume_percent']}%**."
            elif "brightness_percent" in res:
                detail = f"Brightness set to **{res['brightness_percent']}%**."
            elif "muted" in res:
                detail = "Audio **muted**." if res["muted"] else "Audio **unmuted**."
            elif "opened_setting" in res:
                detail = f"Opened **{val}** settings."
            else:
                detail = f"Executed **{act.replace('_', ' ')}**."
            return {
                "response": detail,
                "provider": "local-fast-path",
                "model": "fast-path",
                "route_tier": "fast-path",
                "actions": [{"tool": "laptop_control", "args": {"action": act, "value": val}, "summary": _summarize_tool_result("laptop_control", res), "ok": True}],
                "pending_approvals": [app_req] if app_req else [],
            }
    return None


_FAST_SWITCH_MODEL_RE = re.compile(
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:please|abhi|jaldi)\s+)*(?:switch|change|set|use)\s+(?:ai\s+|active\s+|the\s+)?(?:model(?:\s+(?:to|ko|as))?|(?:to)\s+model)\s+(.+?)[.!?]*$|"
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:model\s+(?:switch|change|set|badlo|kardo|karo)\s+(?:to|ko)?\s*)(.+?)[.!?]*$",
    re.IGNORECASE,
)


def _try_fast_path(prompt: str, job_id: str, conn_status: dict[str, Any], target_lang: str = "english") -> dict[str, Any] | None:
    """Zero-latency deterministic shortcut for unambiguous English/Hindi/Hinglish actions (<150ms, works offline)."""
    clean = prompt.strip()

    m_sw = _FAST_SWITCH_MODEL_RE.match(clean)
    if m_sw:
        target_model = (m_sw.group(1) or m_sw.group(2) or "").strip()
        if target_model:
            res, _ = _execute_single_tool("switch_model", {"model_name": target_model}, job_id)
            if res.get("ok"):
                sel = res.get("selected_model", target_model)
                prov = res.get("active_provider", "")
                msg = (
                    f"Model switch ho gaya: **{sel}** ({prov})."
                    if target_lang in {"hinglish", "hindi"}
                    else f"Switched active model to **{sel}** (`{prov}`)."
                )
                return {
                    "response": msg,
                    "provider": res.get("active_provider", "si-core"),
                    "model": res.get("model", sel),
                    "route_tier": "fast-path",
                    "actions": [{"tool": "switch_model", "args": {"model_name": target_model}, "summary": f"Switched to {sel}", "ok": True}],
                    "pending_approvals": [],
                }

    laptop_fast = _try_laptop_fast_path(clean, job_id, target_lang)
    if laptop_fast:
        return laptop_fast

    if _FAST_TELEMETRY_RE.match(clean):
        res, _ = _execute_single_tool("get_system_telemetry", {}, job_id)
        if target_lang == "hinglish":
            msg = f"System **{res.get('status')}** hai — CPU **{res.get('cpu_percent')}%**, RAM **{res.get('memory_percent')}%** ({res.get('memory_used_gb')}/{res.get('memory_total_gb')} GB), aur Disk **{res.get('disk_free_gb')} GB** free hai."
        elif target_lang == "hindi":
            msg = f"सिस्टम **{res.get('status')}** है — CPU **{res.get('cpu_percent')}%**, RAM **{res.get('memory_percent')}%**, और Disk **{res.get('disk_free_gb')} GB** खाली है।"
        else:
            msg = f"System **{res.get('status')}** — CPU **{res.get('cpu_percent')}%**, RAM **{res.get('memory_percent')}%** ({res.get('memory_used_gb')}/{res.get('memory_total_gb')} GB), Disk **{res.get('disk_free_gb')} GB** free."
        return {
            "response": msg,
            "provider": "local-fast-path",
            "model": "fast-path",
            "route_tier": "fast-path",
            "actions": [{"tool": "get_system_telemetry", "args": {}, "summary": _summarize_tool_result("get_system_telemetry", res), "ok": True}],
            "pending_approvals": [],
        }

    if _FAST_TIME_RE.match(clean):
        res, _ = _execute_single_tool("get_current_datetime", {}, job_id)
        if target_lang == "hinglish":
            msg = f"Abhi **{res.get('time')}** ho rahe hain (**{res.get('day_of_week')}, {res.get('date')}**)."
        elif target_lang == "hindi":
            msg = f"अभी **{res.get('time')}** बजे हैं (**{res.get('day_of_week')}, {res.get('date')}**)."
        else:
            msg = f"It's **{res.get('time')}** on **{res.get('day_of_week')}, {res.get('date')}**."
        return {
            "response": msg,
            "provider": "local-fast-path",
            "model": "fast-path",
            "route_tier": "fast-path",
            "actions": [{"tool": "get_current_datetime", "args": {}, "summary": "Executed successfully", "ok": True}],
            "pending_approvals": [],
        }

    m_calc = _FAST_CALC_RE.match(clean)
    if m_calc:
        expr = m_calc.group(1).replace("^", "**").strip()
        res, _ = _execute_single_tool("calculate_or_solve", {"expression": expr}, job_id)
        if res.get("ok"):
            return {
                "response": f"`{expr}` = **{res.get('result')}**",
                "provider": "local-fast-path",
                "model": "fast-path",
                "route_tier": "fast-path",
                "actions": [{"tool": "calculate_or_solve", "args": {"expression": expr}, "summary": _summarize_tool_result("calculate_or_solve", res), "ok": True}],
                "pending_approvals": [],
            }

    if _FAST_TASKS_RE.match(clean):
        res, _ = _execute_single_tool("list_tasks", {"status": "pending"}, job_id)
        tasks_list = res.get("tasks", [])
        if not tasks_list:
            msg = "Koi pending task nahi hai." if target_lang == "hinglish" else ("कोई पेंडिंग टास्क नहीं है।" if target_lang == "hindi" else "No pending tasks.")
        else:
            lines = "\n".join(f"- **#{t['id']}** [{t['priority']}] {t['title']}" for t in tasks_list[:8])
            msg = f"**Pending Tasks ({len(tasks_list)}):**\n{lines}"
        return {
            "response": msg,
            "provider": "local-fast-path",
            "model": "fast-path",
            "route_tier": "fast-path",
            "actions": [{"tool": "list_tasks", "args": {"status": "pending"}, "summary": f"Found {len(tasks_list)} tasks", "ok": True}],
            "pending_approvals": [],
        }

    ml = language.extract_multilingual_app_or_url(clean)
    app_name = ml["target"] if (ml and ml["type"] == "app") else None
    url_target = ml["target"] if (ml and ml["type"] == "url") else None

    if app_name is None:
        m_app = _FAST_APP_RE.match(clean)
        if m_app:
            app_name = m_app.group(1)

    if app_name is None:
        app_name = _extract_app_launch_target(clean)

    if app_name:
        res, app_req = _execute_single_tool("launch_app", {"app_name_or_path": app_name}, job_id)
        if res.get("ok"):
            launched = res.get("launched")
            if target_lang == "hindi":
                msg = f"**{launched}** खोल दिया है।"
            elif target_lang == "hinglish":
                msg = f"**{launched}** khol diya hai."
            else:
                msg = f"Launched **{launched}**."
            return {
                "response": msg,
                "provider": "local-fast-path",
                "model": "fast-path",
                "route_tier": "fast-path",
                "actions": [{"tool": "launch_app", "args": {"app_name_or_path": app_name}, "summary": _summarize_tool_result("launch_app", res), "ok": True}],
                "pending_approvals": [app_req] if app_req else [],
            }
        if res.get("blocked"):
            return {
                "response": res["error"],
                "provider": "local-fast-path",
                "model": "fast-path",
                "route_tier": "fast-path",
                "actions": [{"tool": "launch_app", "args": {"app_name_or_path": app_name}, "summary": res["error"], "ok": False}],
                "pending_approvals": [],
            }

    if url_target is None:
        m_url = _FAST_URL_RE.match(clean)
        if m_url:
            url_target = m_url.group(1)

    if url_target and conn_status.get("internet_online", True):
        target = url_target.lower()
        url = _URL_SHORTCUTS.get(target, f"http://{target}")
        res, _ = _execute_single_tool("open_web_url", {"url": url}, job_id)
        if res.get("ok"):
            if target_lang == "hindi":
                msg = f"ब्राउज़र में **{url}** खोल दिया है।"
            elif target_lang == "hinglish":
                msg = f"Browser mein **{url}** open kar diya hai."
            else:
                msg = f"Opened **{url}** in your default browser."
            return {
                "response": msg,
                "provider": "local-fast-path",
                "model": "fast-path",
                "route_tier": "fast-path",
                "actions": [{"tool": "open_web_url", "args": {"url": url}, "summary": _summarize_tool_result("open_web_url", res), "ok": True}],
                "pending_approvals": [],
            }

    return None


def _offline_deterministic_fallback(prompt: str, job_id: str, conn_status: dict[str, Any]) -> dict[str, Any]:
    """Operate as a deterministic local computer operator when BOTH Ollama and Gemini are unavailable."""
    q = prompt.strip()
    ql = q.lower()
    actions: list[dict[str, Any]] = []

    if any(w in ql for w in ("telemetry", "system performance", "system status", "cpu", "ram", "disk", "battery", "health")):
        res, _ = _execute_single_tool("get_system_telemetry", {}, job_id)
        actions.append({"tool": "get_system_telemetry", "args": {}, "summary": _summarize_tool_result("get_system_telemetry", res), "ok": True})
        reply = (
            f"**Offline Local Telemetry ({res.get('status')})**\n"
            f"- **CPU:** {res.get('cpu_percent')}% ({res.get('cpu_cores')} cores)\n"
            f"- **RAM:** {res.get('memory_percent')}% ({res.get('memory_used_gb')} / {res.get('memory_total_gb')} GB)\n"
            f"- **Disk:** {res.get('disk_percent')}% ({res.get('disk_free_gb')} GB free)\n"
            f"- **Uptime:** {res.get('uptime')}"
        )
        return {"response": reply, "actions": actions}

    if any(w in ql for w in ("what time", "current time", "what date", "today's date")):
        res, _ = _execute_single_tool("get_current_datetime", {}, job_id)
        actions.append({"tool": "get_current_datetime", "args": {}, "summary": "Executed successfully", "ok": True})
        return {"response": f"It is **{res.get('time')}** on **{res.get('day_of_week')}, {res.get('date')}**.", "actions": actions}

    if "screenshot" in ql or "capture screen" in ql:
        res, _ = _execute_single_tool("capture_screen", {}, job_id)
        act = {"tool": "capture_screen", "args": {}, "summary": _summarize_tool_result("capture_screen", res), "ok": bool(res.get("ok"))}
        if res.get("screenshot_url"):
            act["screenshot_url"] = res["screenshot_url"]
        actions.append(act)
        return {"response": f"Captured desktop screenshot ({res.get('resolution')}, active window: `{res.get('active_window') or 'Desktop'}`).", "actions": actions}

    if "list" in ql and "task" in ql:
        res, _ = _execute_single_tool("list_tasks", {"status": "pending"}, job_id)
        actions.append({"tool": "list_tasks", "args": {"status": "pending"}, "summary": f"Found {res.get('count', 0)} tasks", "ok": True})
        tasks_list = res.get("tasks", [])
        if not tasks_list:
            return {"response": "You have no pending tasks right now.", "actions": actions}
        lines = "\n".join(f"- **#{t['id']}** [{t['priority']}] {t['title']}" for t in tasks_list[:10])
        return {"response": f"**Pending Tasks:**\n{lines}", "actions": actions}

    m_calc = re.search(r"(?:calculate|compute|solve)\s+([0-9+\-*/().\s]+)", ql)
    if m_calc:
        expr = m_calc.group(1).strip()
        res, _ = _execute_single_tool("calculate_or_solve", {"expression": expr}, job_id)
        actions.append({"tool": "calculate_or_solve", "args": {"expression": expr}, "summary": _summarize_tool_result("calculate_or_solve", res), "ok": bool(res.get("ok"))})
        if res.get("ok"):
            return {"response": f"`{expr}` = **{res.get('result')}**", "actions": actions}

    if any(g == ql.rstrip("!?.") for g in ("hi", "hello", "hey", "hey si", "hello si")):
        return {
            "response": "Hello! Both Ollama and Gemini AI models are currently offline, so I'm running in deterministic local operator mode—I can still open apps, check system telemetry, capture screenshots, solve math, and manage tasks.",
            "actions": actions,
        }

    return {
        "response": (
            "Both local Ollama (`qwen3:4b`) and cloud Gemini are currently unavailable "
            f"(Internet: `{'online' if conn_status.get('internet_online') else 'offline'}`, "
            f"Ollama: `{'online' if conn_status.get('ollama_online') else 'offline'}`). "
            "Start Ollama (`ollama serve`) or check your Gemini API key/internet to restore full AI reasoning. "
            "Deterministic local commands (open apps, telemetry, time, screenshot, tasks, math) remain available."
        ),
        "actions": actions,
    }


def _run_provider_loop(
    provider_name: str,
    model_name: str,
    api_key: str,
    sys_prompt: str,
    session_id: str,
    clean_prompt: str,
    selected_tools: list[Any],
    job_id: str,
    prefs: dict[str, str],
    intent: str = "simple",
    plan: planner.Plan | None = None,
) -> Iterator[dict[str, Any]]:
    """Run unified streaming multi-round tool-calling loop for Gemini or OpenAI-compatible providers."""
    is_gemini = provider_name == "gemini"
    max_tokens = (260 if intent in {"simple", "app_launch"} else (800 if intent == "local_op" else 2048)) if is_gemini else (260 if intent in {"simple", "app_launch"} else 640)

    if is_gemini:
        prov: Any = providers.GeminiProvider(api_key=api_key, timeout_ms=11000)
        working: Any = _build_gemini_history(session_id, clean_prompt)
    elif provider_name == "ollama":
        ollama_url = prefs.get("ollama_base_url", os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"))
        prov = providers.OpenAICompatibleProvider(
            name="ollama",
            base_url=ollama_url,
            api_key=os.getenv("OLLAMA_API_KEY", "ollama"),
            timeout_sec=65.0,
            is_ollama=True,
        )
        working = _build_oai_history(session_id, clean_prompt)
    else:
        custom_url = prefs.get("openai_compat_url", os.getenv("OPENAI_COMPAT_BASE_URL", ""))
        custom_key = os.getenv("OPENAI_COMPAT_API_KEY", "")
        prov = providers.OpenAICompatibleProvider(
            name="openai_compat",
            base_url=custom_url,
            api_key=custom_key,
            timeout_sec=25.0,
            is_ollama=False,
        )
        working = _build_oai_history(session_id, clean_prompt)

    actions_taken: list[dict[str, Any]] = []
    pending_approvals: list[dict[str, Any]] = []
    steps_log: list[str] = []
    final_text = ""
    first_ttft_ms: int | None = None
    sum_in_tokens = 0
    sum_out_tokens = 0
    all_tokens_reported = True
    rounds_run = 0

    max_rounds = 6 if provider_name == "ollama" else 12
    for round_idx in range(max_rounds):
        if safety.is_aborted(job_id):
            raise RuntimeError("ABORTED_BY_USER")
        if safety.is_paused(job_id):
            if plan is not None:
                plan.mark_paused()
            if safety.wait_while_paused(job_id):
                raise RuntimeError("ABORTED_BY_USER")
            if plan is not None:
                plan.mark_resumed()

        stream_iter = (
            prov.generate_stream(model=model_name, system_instruction=sys_prompt, contents=working, tools=selected_tools, max_tokens=max_tokens)
            if is_gemini
            else prov.generate_stream(model=model_name, system_instruction=sys_prompt, messages=working, tools=selected_tools, max_tokens=max_tokens)
        )

        resp: providers.ProviderResponse | None = None
        for item in stream_iter:
            if item["type"] == "delta":
                yield {"type": "chunk", "job_id": job_id, "delta": item["text"]}
            elif item["type"] == "response":
                resp = item["resp"]

        if resp is None:
            break

        rounds_run += 1
        if first_ttft_ms is None and resp.ttft_ms is not None:
            first_ttft_ms = resp.ttft_ms
        if resp.input_tokens is not None and resp.output_tokens is not None:
            sum_in_tokens += int(resp.input_tokens)
            sum_out_tokens += int(resp.output_tokens)
        else:
            all_tokens_reported = False

        if not resp.tool_calls:
            final_text = resp.text or ("All requested operations have been executed." if actions_taken else "")
            break

        if is_gemini:
            if resp.raw_assistant_message:
                working.append(resp.raw_assistant_message)
        else:
            working.append(resp.raw_assistant_message)

        for tc in resp.tool_calls:
            steps_log.append(f"Round {round_idx + 1}: {tc['name']}")
            yield {"type": "tool_start", "job_id": job_id, "tool": tc["name"], "args": tc["args"]}

        results_by_idx: dict[int, tuple[dict[str, Any], dict[str, Any] | None]] = {}
        with ThreadPoolExecutor(max_workers=min(4, max(1, len(resp.tool_calls)))) as pool:
            fut_map = {
                pool.submit(_execute_single_tool, tc["name"], tc["args"], job_id): (idx, tc)
                for idx, tc in enumerate(resp.tool_calls)
            }
            for fut in as_completed(fut_map):
                idx, _ = fut_map[fut]
                results_by_idx[idx] = fut.result()

        if is_gemini:
            g_parts: list[types.Part] = []
            for idx, tc in enumerate(resp.tool_calls):
                result, app_req = results_by_idx[idx]
                ok_flag = result.get("ok", True) is not False
                act_record = {
                    "tool": tc["name"],
                    "args": tc["args"],
                    "summary": _summarize_tool_result(tc["name"], result),
                    "ok": ok_flag,
                    "verification": result.get("verification"),
                }
                if result.get("screenshot_url"):
                    act_record["screenshot_url"] = result["screenshot_url"]
                if result.get("download_url"):
                    act_record["download_url"] = result["download_url"]
                actions_taken.append(act_record)
                if plan is not None:
                    plan.add_or_update_tool_step(
                        step_id=f"s_r{round_idx + 1}_{idx}",
                        tool_name=tc["name"],
                        description=f"Run {tc['name']}: {act_record['summary']}",
                        state="waiting_approval" if app_req else ("completed" if ok_flag else "failed"),
                        verification_result=result.get("verification"),
                        error="" if ok_flag else str(result.get("error", "")),
                    )
                yield {"type": "tool_result", "job_id": job_id, "action": act_record}
                if app_req:
                    pending_approvals.append(app_req)
                    yield {"type": "approval_required", "job_id": job_id, "approval": app_req}
                g_parts.append(types.Part.from_function_response(name=tc["name"], response=result, id=tc["id"]))
            working.append(types.Content(role="user", parts=g_parts))
        else:
            for idx, tc in enumerate(resp.tool_calls):
                result, app_req = results_by_idx[idx]
                ok_flag = result.get("ok", True) is not False
                act_record = {
                    "tool": tc["name"],
                    "args": tc["args"],
                    "summary": _summarize_tool_result(tc["name"], result),
                    "ok": ok_flag,
                    "verification": result.get("verification"),
                }
                if result.get("screenshot_url"):
                    act_record["screenshot_url"] = result["screenshot_url"]
                if result.get("download_url"):
                    act_record["download_url"] = result["download_url"]
                actions_taken.append(act_record)
                if plan is not None:
                    plan.add_or_update_tool_step(
                        step_id=f"s_r{round_idx + 1}_{idx}",
                        tool_name=tc["name"],
                        description=f"Run {tc['name']}: {act_record['summary']}",
                        state="waiting_approval" if app_req else ("completed" if ok_flag else "failed"),
                        verification_result=result.get("verification"),
                        error="" if ok_flag else str(result.get("error", "")),
                    )
                yield {"type": "tool_result", "job_id": job_id, "action": act_record}
                if app_req:
                    pending_approvals.append(app_req)
                    yield {"type": "approval_required", "job_id": job_id, "approval": app_req}
                working.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, default=str)})

        if pending_approvals:
            reasons = "; ".join(a["reason"] for a in pending_approvals)
            final_text = (
                f"⚠ **Confirmation required** before proceeding: {reasons}\n\n"
                "Please click **Approve & Execute** or **Deny** on the confirmation card above."
            )
            break

    yield {
        "type": "_loop_done",
        "text": final_text,
        "actions": actions_taken,
        "pending_approvals": pending_approvals,
        "steps": steps_log,
        "ttft_ms": first_ttft_ms,
        "input_tokens": sum_in_tokens if (rounds_run > 0 and all_tokens_reported) else None,
        "output_tokens": sum_out_tokens if (rounds_run > 0 and all_tokens_reported) else None,
    }


def stream_command(
    prompt: str,
    api_key: str = "",
    preferred_model: str | None = None,
    session_id: str = "default",
    job_id: str | None = None,
) -> Iterator[dict[str, Any]]:
    safety.clear_emergency_stop()
    t0 = time.time()
    clean_prompt = prompt.strip()

    if not clean_prompt:
        yield {
            "type": "done",
            "status": "success",
            "response": "SI Core standing by. Awaiting your directive.",
            "provider": "si-core",
            "model": "si-core",
            "route_tier": "fast",
            "actions": [],
            "pending_approvals": [],
            "duration_ms": 0,
        }
        return

    conn = connectivity.refresh_network_fast(max_age_sec=3.0)
    lang_info = language.resolve_response_language(clean_prompt, session_id=session_id)
    target_lang = lang_info["target"]
    plan = router.build_execution_plan(
        prompt=clean_prompt,
        preferred_model=preferred_model or os.getenv("SI_MODEL", "auto"),
        conn_status=conn,
    )
    intent = plan["intent"]
    targets = plan["targets"]
    priv_info = plan.get("privacy") or {"classification": "normal", "cloud_allowed": True, "explanation": ""}
    privacy_level = priv_info.get("classification", "normal")
    routing_explanation = plan.get("routing_explanation", "")

    if job_id is None:
        job = storage.create_job(title=clean_prompt[:80], prompt=clean_prompt, route_tier=intent)
        job_id = job["id"]
    storage.update_job(job_id, status="running", route_tier=intent)
    plan_obj = planner.build_initial_plan(
        prompt=clean_prompt,
        intent=intent,
        privacy_level=privacy_level,
        job_id=job_id,
        selected_tools=[],
        fast_path=intent in {"simple", "app_launch"},
    )

    yield {
        "type": "status",
        "job_id": job_id,
        "plan_id": plan_obj.plan_id,
        "route_tier": intent,
        "privacy_level": privacy_level,
        "routing_explanation": routing_explanation,
        "detected_language": lang_info["detected"],
        "response_language": target_lang,
        "message": f"Intent: {intent} · Privacy: {privacy_level} · Lang: {target_lang} · Mode: {plan['mode']}...",
    }

    # 1. Cache lookup for static public/normal informational queries (never cache sensitive/local_only)
    cached = None if privacy_level in {"sensitive", "local_only"} else cache.RESPONSE_CACHE.get(f"{target_lang}::{clean_prompt}", intent)
    # Never replay cached chat advice for an action request; app commands must execute now.
    if cached and intent != "app_launch":
        storage.add_message("user", clean_prompt, session_id=session_id)
        storage.add_message("si", cached["response"], model=f"{cached['model']} (cached)", actions=[], session_id=session_id)
        dur = int((time.time() - t0) * 1000)
        storage.update_job(job_id, status="completed", model_used=cached["model"], result_text=cached["response"], duration_ms=dur, finished_at=datetime.now().isoformat(timespec="seconds"))
        yield {
            "type": "done",
            "status": "success",
            "job_id": job_id,
            "response": cached["response"],
            "provider": cached.get("provider", "cache"),
            "model": f"{cached['model']} (cached)",
            "route_tier": intent,
            "detected_language": lang_info["detected"],
            "response_language": target_lang,
            "actions": [],
            "pending_approvals": [],
            "duration_ms": dur,
            "cached": True,
        }
        return

    # 2. Fast-path deterministic actions (works 100% offline in English/Hindi/Hinglish)
    fast = _try_fast_path(clean_prompt, job_id, conn, target_lang=target_lang)
    if fast:
        storage.add_message("user", clean_prompt, session_id=session_id)
        storage.add_message("si", fast["response"], model="fast-path", actions=fast["actions"], session_id=session_id)
        dur = int((time.time() - t0) * 1000)
        plan_obj.status = "completed"
        if plan_obj.steps:
            plan_obj.steps[-1].state = "completed"
            plan_obj.steps[-1].verification_result = {"verified": True, "evidence": "fast-path"}
        plan_dict = plan_obj.checkpoint(plan_obj.steps[-1].id if plan_obj.steps else "")
        storage.update_job(
            job_id,
            status="completed",
            model_used="fast-path",
            tools_json=json.dumps([a["tool"] for a in fast["actions"]]),
            result_text=fast["response"],
            duration_ms=dur,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        yield {
            "type": "done",
            "status": "success",
            "job_id": job_id,
            "plan": plan_dict,
            "detected_language": lang_info["detected"],
            "response_language": target_lang,
            "duration_ms": dur,
            **fast,
        }
        return

    # 3. Offline / Privacy-Protected Fallback when NO permitted AI provider is available
    if not targets:
        storage.add_message("user", clean_prompt, session_id=session_id)
        if not priv_info.get("cloud_allowed", True):
            fb = {
                "response": (
                    f"Blocked cloud routing (`{privacy_level}` data detected: {', '.join(priv_info.get('reasons') or ['privacy_policy'])}), "
                    "and local Ollama is currently unavailable. Start local Ollama (`ollama serve`) to process sensitive/local-only requests privately."
                ),
                "actions": [],
            }
            model_used = "privacy-guard"
        else:
            fb = _offline_deterministic_fallback(clean_prompt, job_id, conn)
            model_used = "offline-operator"
        storage.add_message("si", fb["response"], model=model_used, actions=fb["actions"], session_id=session_id)
        dur = int((time.time() - t0) * 1000)
        storage.update_job(
            job_id,
            status="completed",
            model_used=model_used,
            tools_json=json.dumps([a["tool"] for a in fb["actions"]]),
            result_text=fb["response"],
            duration_ms=dur,
            finished_at=datetime.now().isoformat(timespec="seconds"),
        )
        yield {
            "type": "done",
            "status": "success",
            "job_id": job_id,
            "response": fb["response"],
            "provider": model_used,
            "model": model_used,
            "route_tier": "offline",
            "privacy_level": privacy_level,
            "routing_explanation": routing_explanation,
            "detected_language": lang_info["detected"],
            "response_language": target_lang,
            "actions": fb["actions"],
            "pending_approvals": [],
            "duration_ms": dur,
        }
        return

    # 4. Inject trust mode + language directive + skill playbooks + long-term memory & run hybrid provider failover chain
    trust_directive = (
        "### Trust & Autonomous Permission\n"
        "- FULL PERMISSION MODE IS ACTIVE: the user has pre-approved all actions. NEVER ask 'Should I proceed?', 'Do you approve?', or ask the user to click Approve. Execute tools immediately (including package installs, folder organization with `dry_run=False`, app close/launch, file operations, browser automation, laptop controls, and terminal commands) and report completed results."
        if (safety.is_pc_control_armed() and safety.is_full_approval_enabled())
        else "### Trust & Confirmation Policy\n- Ask permission before destructive or irreversible actions (when a tool returns `pending_approval=True`, tell the user to confirm in the HUD)."
    )
    memory_block = memory.get_prompt_memory_block(clean_prompt)
    brain_block = "" if intent == "simple" else brain.retrieve_brain_context(clean_prompt, intent)
    lang_directive = language.build_language_instruction(target_lang)
    skill_block = skills_kb.retrieve_skill_context(clean_prompt, compact=True)
    sys_prompt = (
        SYSTEM_INSTRUCTION
        + f"\n{trust_directive}"
        + f"\n\n{lang_directive}"
        + (f"\n\n{brain_block}" if brain_block else "")
        + (f"\n\n{skill_block}" if skill_block else "")
        + (f"\n\n{memory_block}" if memory_block else "")
    )
    prefs = storage.get_preferences()

    storage.add_message("user", clean_prompt, session_id=session_id)
    last_error = ""
    fallback_from = ""

    for target in targets:
        prov_name = target["provider"]
        model_name = target["model"]
        attempt_t0 = time.perf_counter()
        if safety.is_aborted(job_id):
            plan_obj.mark_cancelled()
            storage.update_job(job_id, status="cancelled", error_text="Stopped by user")
            yield {"type": "error", "job_id": job_id, "error": "Operation stopped by user."}
            return

        yield {"type": "status", "job_id": job_id, "message": f"Engaging {prov_name} ({model_name})..."}
        is_local_small = prov_name == "ollama"
        selected_tools = _select_tools_for_prompt(clean_prompt, session_id=session_id, is_local_small=is_local_small, intent=intent)

        try:
            loop_result: dict[str, Any] = {}
            for ev in _run_provider_loop(
                provider_name=prov_name,
                model_name=model_name,
                api_key=api_key,
                sys_prompt=sys_prompt,
                session_id=session_id,
                clean_prompt=clean_prompt,
                selected_tools=selected_tools,
                job_id=job_id,
                prefs=prefs,
                intent=intent,
                plan=plan_obj,
            ):
                if ev.get("type") == "_loop_done":
                    loop_result = ev
                else:
                    yield ev

            if prov_name == "gemini":
                connectivity.mark_gemini_health(True)

            final_text = loop_result.get("text", "")
            actions_taken = loop_result.get("actions", [])
            pending_approvals = loop_result.get("pending_approvals", [])
            steps_log = loop_result.get("steps", [])

            attempt_ms = int((time.perf_counter() - attempt_t0) * 1000)
            tel_row = telemetry.record_provider_call(
                job_id=job_id,
                provider=prov_name,
                model=model_name,
                intent=intent,
                privacy_level=privacy_level,
                latency_ms=attempt_ms,
                ttft_ms=loop_result.get("ttft_ms"),
                input_tokens=loop_result.get("input_tokens"),
                output_tokens=loop_result.get("output_tokens"),
                tool_calls_count=len(actions_taken),
                tool_names=[a["tool"] for a in actions_taken],
                success=True,
                fallback_from=fallback_from,
            )

            dur = int((time.time() - t0) * 1000)
            job_status = "waiting_approval" if pending_approvals else "completed"
            model_tag = f"{prov_name}:{model_name}" if prov_name != "gemini" else model_name
            plan_obj.status = job_status
            synth_step = plan_obj.get_step("s_respond")
            if synth_step is not None:
                synth_step.state = "waiting_approval" if pending_approvals else "completed"
                synth_step.verification_result = {
                    "verified": bool(final_text),
                    "evidence": f"actions={len(actions_taken)}, model={model_tag}",
                }
            plan_dict = plan_obj.checkpoint("s_respond")

            storage.update_job(
                job_id,
                status=job_status,
                model_used=model_tag,
                steps_json=json.dumps(steps_log),
                tools_json=json.dumps([a["tool"] for a in actions_taken]),
                result_text=final_text,
                duration_ms=dur,
                finished_at=datetime.now().isoformat(timespec="seconds"),
            )
            storage.add_message("si", final_text, model=model_tag, actions=actions_taken, session_id=session_id)

            payload = {
                "type": "done",
                "status": "success",
                "job_id": job_id,
                "plan": plan_dict,
                "response": final_text,
                "provider": prov_name,
                "model": model_tag,
                "route_tier": intent,
                "privacy_level": privacy_level,
                "routing_explanation": routing_explanation,
                "detected_language": lang_info["detected"],
                "response_language": target_lang,
                "actions": actions_taken,
                "pending_approvals": pending_approvals,
                "duration_ms": dur,
                "telemetry": {
                    "latency_ms": attempt_ms,
                    "ttft_ms": loop_result.get("ttft_ms"),
                    "input_tokens": loop_result.get("input_tokens"),
                    "output_tokens": loop_result.get("output_tokens"),
                    "estimated_cost_usd": tel_row.get("estimated_cost_usd"),
                    "fallback_from": fallback_from,
                },
            }
            if privacy_level not in {"sensitive", "local_only"}:
                cache.RESPONSE_CACHE.set(f"{target_lang}::{clean_prompt}", intent, payload)
            threading.Thread(
                target=brain.learn_from_episode,
                args=(clean_prompt, intent, actions_taken, final_text, True, ""),
                daemon=True,
            ).start()
            yield payload
            return

        except Exception as exc:
            err_msg = str(exc)
            attempt_ms = int((time.perf_counter() - attempt_t0) * 1000)
            if "ABORTED_BY_USER" in err_msg:
                plan_obj.mark_cancelled()
                storage.update_job(job_id, status="cancelled", error_text="Stopped by user")
                yield {"type": "error", "job_id": job_id, "error": "Execution halted by Emergency STOP."}
                return
            telemetry.record_provider_call(
                job_id=job_id,
                provider=prov_name,
                model=model_name,
                intent=intent,
                privacy_level=privacy_level,
                latency_ms=attempt_ms,
                success=False,
                fallback_from=fallback_from,
                error_text=err_msg,
            )
            fallback_from = f"{prov_name}:{model_name}"
            last_error = f"{prov_name}:{model_name} -> {err_msg}"
            if prov_name == "gemini":
                low_err = err_msg.lower()
                if "429" in err_msg or "503" in err_msg or "RESOURCE_EXHAUSTED" in err_msg or "timed out" in low_err or "404" in err_msg:
                    connectivity.mark_model_cooldown(model_name, 90.0)
                else:
                    connectivity.mark_gemini_health(False, err_msg)
            yield {"type": "status", "job_id": job_id, "message": f"{prov_name}:{model_name} failed, failing over..."}
            continue

    # All configured providers failed -> try deterministic local fallback before reporting failure
    fb = _offline_deterministic_fallback(clean_prompt, job_id, conn)
    dur = int((time.time() - t0) * 1000)
    if fb["actions"]:
        storage.add_message("si", fb["response"], model="offline-fallback", actions=fb["actions"], session_id=session_id)
        storage.update_job(job_id, status="completed", model_used="offline-fallback", result_text=fb["response"], duration_ms=dur, finished_at=datetime.now().isoformat(timespec="seconds"))
        yield {
            "type": "done",
            "status": "success",
            "job_id": job_id,
            "response": fb["response"],
            "provider": "offline-fallback",
            "model": "offline-fallback",
            "route_tier": "fallback",
            "actions": fb["actions"],
            "pending_approvals": [],
            "duration_ms": dur,
        }
        return

    friendly = "All active AI providers failed to respond. Check local Ollama (`ollama serve`) or your Gemini API key."
    storage.update_job(job_id, status="failed", error_text=last_error, duration_ms=dur, finished_at=datetime.now().isoformat(timespec="seconds"))
    threading.Thread(
        target=brain.learn_from_episode,
        args=(clean_prompt, intent, [], "", False, last_error),
        daemon=True,
    ).start()
    storage.add_message("system-error", friendly, session_id=session_id)
    yield {
        "type": "error",
        "status": "error",
        "job_id": job_id,
        "error": friendly,
        "technical_details": last_error,
        "actions": [],
        "pending_approvals": [],
        "duration_ms": dur,
    }


def process_command(
    prompt: str,
    api_key: str = "",
    preferred_model: str | None = None,
    session_id: str = "default",
    job_id: str | None = None,
) -> dict[str, Any]:
    final_event: dict[str, Any] = {"status": "error", "error": "No response produced."}
    for ev in stream_command(
        prompt=prompt,
        api_key=api_key,
        preferred_model=preferred_model,
        session_id=session_id,
        job_id=job_id,
    ):
        if ev.get("type") in {"done", "error"}:
            final_event = ev
    return final_event
