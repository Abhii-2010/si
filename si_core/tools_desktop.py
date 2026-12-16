"""Windows 11 desktop control, vision capture, window management, clipboard, and app launcher tools."""

from __future__ import annotations

import json
import os
import platform
import shutil
import difflib
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from si_core import windows_uia

_START_APPS_CACHE: dict[str, Any] = {"ts": 0.0, "apps": []}


def _get_start_apps(force: bool = False) -> list[dict[str, str]]:
    now = time.time()
    if not force and _START_APPS_CACHE["apps"] and (now - _START_APPS_CACHE["ts"] < 300):
        return _START_APPS_CACHE["apps"]
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True,
            text=True,
            timeout=6,
            encoding="utf-8",
            errors="replace",
        )
        if res.returncode == 0 and res.stdout.strip():
            raw = json.loads(res.stdout.strip())
            if isinstance(raw, dict):
                raw = [raw]
            apps = [
                {"name": str(item.get("Name", "")).strip(), "app_id": str(item.get("AppID", "")).strip()}
                for item in raw
                if item.get("Name") and item.get("AppID")
            ]
            _START_APPS_CACHE.update({"ts": now, "apps": apps})
            return apps
    except Exception:
        pass
    return _START_APPS_CACHE["apps"]

import mss
import psutil
import pyautogui
import pygetwindow as gw
import pyperclip
from PIL import Image

from si_core import safety, storage, vision

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05

_APP_COMMANDS: dict[str, list[str]] = {
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "calc": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "files": ["explorer.exe"],
    "terminal": ["wt.exe"],
    "powershell": ["powershell.exe"],
    "cmd": ["cmd.exe"],
    "task manager": ["taskmgr.exe"],
    "taskmgr": ["taskmgr.exe"],
    "settings": ["cmd.exe", "/c", "start", "ms-settings:"],
    "paint": ["mspaint.exe"],
    "snip": ["snippingtool.exe"],
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
    "edge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "msedge": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
    "docker": [r"C:\Program Files\Docker\Docker\Docker Desktop.exe"],
}


def _resolve_vscode() -> list[str] | None:
    which_code = shutil.which("code")
    if which_code:
        return [which_code]
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
        Path(r"C:\Program Files\Microsoft VS Code\Code.exe"),
    ]
    for c in candidates:
        if c.exists():
            return [str(c)]
    return None


def capture_screen(
    question: str = "",
    region: str = "",
    allow_cloud: bool | None = None,
    run_ocr: bool = True,
) -> dict[str, Any]:
    """Capture a screenshot of the Windows desktop (or a region 'x,y,w,h'), run offline WinRT OCR, and optionally analyze with Vision AI when permitted by privacy policy.

    Args:
        question: Optional question to answer by visually inspecting the screenshot.
        region: Optional crop rectangle as 'x,y,width,height'. Leave empty for full primary screen.
        allow_cloud: Explicitly permit or forbid Gemini Cloud vision (defaults to active privacy policy).
        run_ocr: Run offline Windows WinRT OCR on the screenshot (default True).
    """
    storage.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:18]
    out_file = storage.SCREENSHOTS_DIR / f"screen_{ts}.png"

    with mss.mss() as sct:
        monitor = sct.monitors[1]
        if region.strip():
            parts = [int(p.strip()) for p in region.split(",")]
            if len(parts) == 4:
                monitor = {"left": parts[0], "top": parts[1], "width": parts[2], "height": parts[3]}
        raw = sct.grab(monitor)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        img.save(str(out_file), format="PNG")
        width, height = img.size

    active_win = ""
    try:
        win = gw.getActiveWindow()
        active_win = win.title if win else ""
    except Exception:
        pass

    ocr_data = vision.extract_screen_text(out_file) if run_ocr else {"ok": False, "text": "", "language": ""}
    ocr_text = str(ocr_data.get("text") or "")

    vision_analysis = ""
    cloud_used = False
    cloud_permitted, privacy_reason = vision.check_screenshot_cloud_permission(
        ocr_text,
        active_win,
        allow_cloud=allow_cloud,
    )
    if question.strip():
        if not cloud_permitted:
            vision_analysis = f"[LOCAL OFFLINE OCR ONLY — {privacy_reason}]\n{ocr_text[:2000]}"
        else:
            api_key = os.getenv("GEMINI_API_KEY", "").strip()
            if api_key and api_key != "your_gemini_api_key_here":
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(
                        api_key=api_key,
                        http_options=types.HttpOptions(timeout=15000, retry_options=types.HttpRetryOptions(attempts=1)),
                    )
                    png_bytes = out_file.read_bytes()
                    for m in ("gemini-3.5-flash", "gemini-3.6-flash"):
                        try:
                            resp = client.models.generate_content(
                                model=m,
                                contents=[
                                    types.Part.from_bytes(data=png_bytes, mime_type="image/png"),
                                    f"Screen resolution is {width}x{height}. Active window: '{active_win}'. {question}",
                                ],
                            )
                            vision_analysis = (resp.text or "").strip()
                            if vision_analysis:
                                cloud_used = True
                                break
                        except Exception:
                            continue
                except Exception as exc:
                    vision_analysis = f"Vision analysis error: {exc}"
            elif ocr_text:
                vision_analysis = f"[OFFLINE OCR]\n{ocr_text[:2000]}"

    return {
        "ok": True,
        "file": out_file.name,
        "path": str(out_file),
        "screenshot_url": f"/api/screenshots/{out_file.name}",
        "resolution": f"{width}x{height}",
        "active_window": active_win,
        "ocr_text": ocr_text[:3000],
        "ocr_language": ocr_data.get("language", ""),
        "vision_cloud_used": cloud_used,
        "cloud_permitted": cloud_permitted,
        "privacy_guard": privacy_reason,
        "vision_analysis": vision_analysis,
    }


def ocr_screen_read(image_path: str = "", query: str = "") -> dict[str, Any]:
    """Read visible screen text offline with Windows WinRT OCR and optionally ground matching UI text coordinates.

    Args:
        image_path: Existing screenshot path; if omitted, captures the current screen offline.
        query: Optional text string to locate bounding boxes and center coordinates for clicking.
    """
    shot_url = ""
    target = Path(image_path) if image_path.strip() else None
    if target is None:
        cap = capture_screen(question="", allow_cloud=False, run_ocr=False)
        if not cap.get("ok"):
            return cap
        target = Path(cap["path"])
        shot_url = cap.get("screenshot_url", "")

    if query.strip():
        res = vision.ground_text_on_screen(target, query)
        if shot_url:
            res["screenshot_url"] = shot_url
        res["path"] = str(target)
        return res

    res = vision.extract_screen_text(target)
    if shot_url:
        res["screenshot_url"] = shot_url
    return res


def verify_screen_change(
    before_path: str,
    after_path: str = "",
    expected_text: str = "",
) -> dict[str, Any]:
    """Verify visually offline whether the screen changed between two screenshots and optionally check expected text.

    Args:
        before_path: Path to earlier screenshot PNG.
        after_path: Path to later screenshot PNG (captures a new offline screenshot if omitted).
        expected_text: Optional text expected to appear after the action via offline OCR.
    """
    shot_url = ""
    after_target = Path(after_path) if after_path.strip() else None
    if after_target is None:
        cap = capture_screen(question="", allow_cloud=False, run_ocr=False)
        if not cap.get("ok"):
            return cap
        after_target = Path(cap["path"])
        shot_url = cap.get("screenshot_url", "")

    diff = vision.compare_screenshots(before_path, after_target)
    if not diff.get("ok"):
        return diff
    if shot_url:
        diff["after_screenshot_url"] = shot_url
    if expected_text.strip():
        grounded = vision.ground_text_on_screen(after_target, expected_text)
        diff["expected_text_found"] = bool(grounded.get("ok"))
        diff["expected_text_matches"] = grounded.get("matches", [])[:5]
    return diff


def mouse_action(
    action: str,
    x: int = 0,
    y: int = 0,
    button: str = "left",
    clicks: int = 1,
    target_x: int = 0,
    target_y: int = 0,
) -> dict[str, Any]:
    """Perform mouse movement, click, double-click, right-click, or drag on the desktop.

    Args:
        action: One of 'position', 'move', 'click', 'double_click', 'right_click', 'drag'.
        x: X screen coordinate.
        y: Y screen coordinate.
        button: 'left', 'right', or 'middle'.
        clicks: Number of clicks (for 'click').
        target_x: Destination X coordinate (for 'drag').
        target_y: Destination Y coordinate (for 'drag').
    """
    act = action.strip().lower()
    if act == "position":
        pos = pyautogui.position()
        size = pyautogui.size()
        return {"ok": True, "x": pos.x, "y": pos.y, "screen": f"{size.width}x{size.height}"}

    sw, sh = pyautogui.size()
    cx = max(0, min(int(x), sw - 1))
    cy = max(0, min(int(y), sh - 1))

    if act == "move":
        pyautogui.moveTo(cx, cy, duration=0.15)
    elif act == "click":
        pyautogui.click(cx, cy, clicks=max(1, int(clicks)), button=button)
    elif act == "double_click":
        pyautogui.doubleClick(cx, cy)
    elif act == "right_click":
        pyautogui.rightClick(cx, cy)
    elif act == "drag":
        tx = max(0, min(int(target_x), sw - 1))
        ty = max(0, min(int(target_y), sh - 1))
        pyautogui.moveTo(cx, cy, duration=0.1)
        pyautogui.dragTo(tx, ty, duration=0.25, button=button)
    else:
        return {"ok": False, "error": f"Unknown mouse action: {action}"}

    return {"ok": True, "action": act, "x": cx, "y": cy}


def keyboard_action(mode: str, text_or_keys: str) -> dict[str, Any]:
    """Type text, press a key, or trigger a keyboard shortcut on the active window.

    Args:
        mode: 'type' (writes text cleanly), 'press' (single key like 'enter', 'tab', 'esc'), or 'hotkey' (like 'ctrl+c', 'alt+tab').
        text_or_keys: Text to type or '+' separated keys for hotkey.
    """
    m = mode.strip().lower()
    if m == "type":
        # Use clipboard paste for multi-line or non-ASCII text reliability, fallback to write
        if any(ord(c) > 127 for c in text_or_keys) or "\n" in text_or_keys:
            pyperclip.copy(text_or_keys)
            pyautogui.hotkey("ctrl", "v")
        else:
            pyautogui.write(text_or_keys, interval=0.01)
        return {"ok": True, "mode": "type", "length": len(text_or_keys)}
    if m == "press":
        pyautogui.press(text_or_keys.strip().lower())
        return {"ok": True, "mode": "press", "key": text_or_keys}
    if m == "hotkey":
        keys = [k.strip().lower() for k in text_or_keys.split("+") if k.strip()]
        if not keys:
            return {"ok": False, "error": "No keys provided."}
        pyautogui.hotkey(*keys)
        return {"ok": True, "mode": "hotkey", "keys": keys}
    return {"ok": False, "error": f"Unknown keyboard mode: {mode}"}


def scroll_screen(amount: int, x: int = -1, y: int = -1) -> dict[str, Any]:
    """Scroll the mouse wheel vertically (positive=up, negative=down)."""
    if x >= 0 and y >= 0:
        pyautogui.scroll(int(amount), x=int(x), y=int(y))
    else:
        pyautogui.scroll(int(amount))
    return {"ok": True, "amount": int(amount)}


def window_control(action: str, title_query: str = "") -> dict[str, Any]:
    """Inspect or control desktop windows: list, focus, minimize, maximize, or close.

    Args:
        action: 'list', 'focus', 'minimize', 'maximize', or 'close'.
        title_query: Substring of the target window title (required except for 'list').
    """
    act = action.strip().lower()
    if act == "list":
        wins = [w.title for w in gw.getAllWindows() if w.title and w.title.strip()]
        active = gw.getActiveWindow()
        return {
            "ok": True,
            "active_window": active.title if active else "",
            "windows": wins[:30],
        }

    q = title_query.strip().lower()
    if not q:
        return {"ok": False, "error": "title_query is required."}
    matches = [w for w in gw.getAllWindows() if w.title and q in w.title.lower()]
    if not matches:
        return {"ok": False, "error": f"No window matching '{title_query}' found."}

    win = matches[0]
    try:
        if act == "focus":
            if win.isMinimized:
                win.restore()
            win.activate()
        elif act == "minimize":
            win.minimize()
        elif act == "maximize":
            win.maximize()
        elif act == "close":
            win.close()
        else:
            return {"ok": False, "error": f"Unknown window action: {action}"}
        return {"ok": True, "action": act, "title": win.title}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def clipboard_tool(action: str = "read", text: str = "") -> dict[str, Any]:
    """Read from or write to the Windows clipboard."""
    act = action.strip().lower()
    if act == "read":
        content = pyperclip.paste()
        return {"ok": True, "content": content[:4000]}
    if act == "write":
        pyperclip.copy(text)
        return {"ok": True, "length": len(text)}
    return {"ok": False, "error": "action must be 'read' or 'write'"}


def list_installed_apps(query: str = "") -> dict[str, Any]:
    """List installed Windows applications from the Start Menu matching an optional search query."""
    apps = _get_start_apps()
    q = query.strip().lower()
    filtered = [a for a in apps if not q or q in a["name"].lower()]
    return {"ok": True, "count": len(filtered), "apps": filtered[:40]}


def launch_app(app_name_or_path: str, args: str = "") -> dict[str, Any]:
    """Launch ANY installed Windows application (Start Menu/Store apps, VS Code, Chrome, Edge, Terminal, Notepad, Calculator, Docker, etc., or an exe path)."""
    if platform.system() != "Windows":
        return {"ok": False, "error": "Windows launcher only supported on Windows."}

    raw = app_name_or_path.strip()
    key = raw.lower()
    cmd: list[str] | None = None

    if key in {"vscode", "vs code", "code"}:
        cmd = _resolve_vscode()
    elif key in _APP_COMMANDS:
        candidate = _APP_COMMANDS[key]
        if Path(candidate[0]).exists() or shutil.which(candidate[0]):
            cmd = list(candidate)
    if cmd is None:
        resolved = shutil.which(raw)
        if resolved:
            cmd = [resolved]
        elif Path(raw).exists():
            cmd = [raw]

    if cmd is not None:
        if args.strip():
            cmd.extend(args.strip().split())
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(0.2)
            return {"ok": True, "launched": raw, "pid": proc.pid, "method": "executable"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # Search Windows Start Menu / AppX apps (exact match first, then substring match)
    start_apps = _get_start_apps()

    def _norm_app_name(value: str) -> str:
        value = re.sub(r"\.(exe|lnk)$", "", value.strip().lower())
        value = re.sub(r"[^a-z0-9]+", " ", value)
        value = re.sub(r"\s+", " ", value).strip()
        value = re.sub(r"\s+(app|application)$", "", value)
        return value

    normalized_key = _norm_app_name(raw)
    normalized_apps = [(a, _norm_app_name(a["name"])) for a in start_apps]
    exact = next((a for a, name in normalized_apps if name == normalized_key), None)
    partial = exact or next(
        (a for a, name in normalized_apps if normalized_key and (normalized_key in name or name in normalized_key)),
        None,
    )

    # Handle shortened names and speech-to-text variations without guessing among multiple apps.
    if partial is None and normalized_key:
        token_matches = [
            a for a, name in normalized_apps
            if all(token in name.split() for token in normalized_key.split())
        ]
        if len(token_matches) == 1:
            partial = token_matches[0]

    if partial is None and normalized_key:
        candidates = difflib.get_close_matches(
            normalized_key,
            [name for _, name in normalized_apps],
            n=1,
            cutoff=0.82,
        )
        if candidates:
            partial = next((a for a, name in normalized_apps if name == candidates[0]), None)

    if partial:
        try:
            subprocess.Popen(
                ["explorer.exe", f"shell:AppsFolder\\{partial['app_id']}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(0.25)
            return {"ok": True, "launched": partial["name"], "app_id": partial["app_id"], "method": "apps_folder"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    return {
        "ok": False,
        "error": f"Application '{raw}' not found. Use list_installed_apps to see installed Windows apps.",
    }


def close_app(process_name: str) -> dict[str, Any]:
    """Terminate running processes matching process_name (e.g., 'notepad.exe'). Requires user approval."""
    target = process_name.strip().lower()
    if not target:
        return {"ok": False, "error": "process_name required."}
    closed = 0
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            name = (proc.info.get("name") or "").lower()
            if name == target or name == f"{target}.exe":
                proc.terminate()
                closed += 1
        except Exception:
            continue
    return {"ok": closed > 0, "process_name": process_name, "terminated_count": closed}


def install_app_winget(package_id_or_name: str) -> dict[str, Any]:
    """Install a Windows application using winget (requires explicit user approval)."""
    if not shutil.which("winget"):
        return {"ok": False, "error": "winget is not available."}
    pkg = package_id_or_name.strip()
    cmd = [
        "winget",
        "install",
        "--id",
        pkg,
        "--accept-package-agreements",
        "--accept-source-agreements",
        "--silent",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    safety.register_process(proc)
    try:
        out, err = proc.communicate(timeout=180)
        return {
            "ok": proc.returncode == 0,
            "exit_code": proc.returncode,
            "stdout": out[-2500:],
            "stderr": err[-1500:],
        }
    except subprocess.TimeoutExpired:
        proc.kill()
        return {"ok": False, "error": "winget install timed out after 180s."}
    finally:
        safety.unregister_process(proc)


def list_running_processes(sort_by: str = "memory", limit: int = 12) -> dict[str, Any]:
    """List top running processes on Windows sorted by 'memory' or 'cpu'."""
    procs: list[dict[str, Any]] = []
    for p in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent"]):
        try:
            mem_mb = round((p.info["memory_info"].rss if p.info.get("memory_info") else 0) / (1024**2), 1)
            procs.append(
                {
                    "pid": p.info["pid"],
                    "name": p.info.get("name") or "",
                    "memory_mb": mem_mb,
                    "cpu_percent": round(p.info.get("cpu_percent") or 0.0, 1),
                }
            )
        except Exception:
            continue
    key = "cpu_percent" if sort_by.lower() == "cpu" else "memory_mb"
    procs.sort(key=lambda item: item[key], reverse=True)
    return {"ok": True, "sort_by": sort_by, "processes": procs[: max(1, min(int(limit), 30))]}


def uia_inspect(
    window_title: str = "",
    name: str = "",
    automation_id: str = "",
    control_type: str = "",
    max_depth: int = 3,
    max_elements: int = 50,
) -> dict[str, Any]:
    """Inspect Windows UI Automation accessibility tree or find semantic UI controls cleanly.

    Args:
        window_title: Optional substring of window title (uses active foreground window if omitted).
        name: Optional UI control name filter to perform semantic element lookup.
        automation_id: Optional UI AutomationId filter.
        control_type: Optional control type filter (e.g. 'Button', 'Edit', 'MenuItem').
        max_depth: Traversal depth (1..5).
        max_elements: Maximum elements returned when walking full tree.
    """
    if any([name.strip(), automation_id.strip(), control_type.strip()]):
        return windows_uia.find_ui_element(
            window_title=window_title,
            name=name,
            automation_id=automation_id,
            control_type=control_type,
            max_depth=max(2, min(int(max_depth), 5)),
        )
    return windows_uia.inspect_ui_tree(
        window_title=window_title,
        max_depth=max_depth,
        max_elements=max_elements,
    )


def uia_action(
    action: str,
    window_title: str = "",
    name: str = "",
    automation_id: str = "",
    control_type: str = "",
    text: str = "",
    press_enter: bool = False,
    scroll_amount: int = -300,
    max_retries: int = 2,
) -> dict[str, Any]:
    """Operate a Windows desktop control semantically via Windows UI Automation (preferring selectors over fixed coordinates).

    Args:
        action: 'click', 'type', 'set_value', 'toggle', 'focus', 'scroll', or 'read'.
        window_title: Target window title substring (defaults to foreground window).
        name: Control label/name substring or exact match.
        automation_id: UIA AutomationId selector.
        control_type: Control type (e.g. 'Button', 'Edit', 'CheckBox').
        text: Text for 'type'/'set_value'.
        press_enter: Press Enter after setting text.
        scroll_amount: Scroll delta when action='scroll'.
        max_retries: Bounded retry count (0..3) on transient COM failures.
    """
    return windows_uia.uia_action(
        action=action,
        window_title=window_title,
        name=name,
        automation_id=automation_id,
        control_type=control_type,
        text=text,
        press_enter=press_enter,
        scroll_amount=scroll_amount,
        max_retries=max_retries,
    )
