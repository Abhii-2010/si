"""Single-command Windows 11 hardware, OS, media, power, and compound laptop mode controller."""

from __future__ import annotations

import ctypes
import json
import platform
import subprocess
from typing import Any

import comtypes
from pycaw.pycaw import AudioUtilities

from si_core import storage, tools_desktop, tools_files_dev

_VK_CODES = {
    "media_play_pause": 0xB3,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "volume_mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
}

_SETTINGS_URIS = {
    "wifi": "ms-settings:network-wifi",
    "wi-fi": "ms-settings:network-wifi",
    "bluetooth": "ms-settings:bluetooth",
    "sound": "ms-settings:sound",
    "audio": "ms-settings:sound",
    "display": "ms-settings:display",
    "brightness": "ms-settings:display",
    "nightlight": "ms-settings:nightlight",
    "battery": "ms-settings:batterysaver",
    "power": "ms-settings:powersleep",
    "apps": "ms-settings:appsfeatures",
    "storage": "ms-settings:storagesense",
    "updates": "ms-settings:windowsupdate",
    "update": "ms-settings:windowsupdate",
    "privacy": "ms-settings:privacy",
}


def _tap_vk(vk_code: int) -> None:
    ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)


def _get_volume_endpoint():
    comtypes.CoInitialize()
    dev = AudioUtilities.GetSpeakers()
    return dev.EndpointVolume


def _read_volume() -> tuple[int, bool]:
    try:
        ep = _get_volume_endpoint()
        pct = round(float(ep.GetMasterVolumeLevelScalar()) * 100)
        muted = bool(ep.GetMute())
        return pct, muted
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def _set_volume(percent: int) -> int:
    clamped = max(0, min(100, int(percent)))
    try:
        ep = _get_volume_endpoint()
        ep.SetMasterVolumeLevelScalar(clamped / 100.0, None)
        if clamped > 0:
            ep.SetMute(0, None)
        return round(float(ep.GetMasterVolumeLevelScalar()) * 100)
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def _set_mute(mute: bool) -> bool:
    try:
        ep = _get_volume_endpoint()
        ep.SetMute(1 if mute else 0, None)
        return bool(ep.GetMute())
    finally:
        try:
            comtypes.CoUninitialize()
        except Exception:
            pass


def _read_brightness() -> int | None:
    try:
        res = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1 -ExpandProperty CurrentBrightness)",
            ],
            capture_output=True,
            text=True,
            timeout=4,
        )
        if res.returncode == 0 and res.stdout.strip().isdigit():
            return int(res.stdout.strip())
    except Exception:
        pass
    return None


def _set_brightness(percent: int) -> dict[str, Any]:
    clamped = max(0, min(100, int(percent)))
    res = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, {clamped})",
        ],
        capture_output=True,
        text=True,
        timeout=5,
    )
    if res.returncode != 0:
        return {"ok": False, "error": res.stderr.strip() or "Brightness WMI call failed"}
    actual = _read_brightness()
    return {"ok": True, "brightness_percent": actual if actual is not None else clamped}


def _set_windows_theme(dark: bool) -> dict[str, Any]:
    val = 0 if dark else 1
    cmd = (
        f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name 'AppsUseLightTheme' -Value {val}; "
        f"Set-ItemProperty -Path 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize' -Name 'SystemUsesLightTheme' -Value {val}"
    )
    res = subprocess.run(["powershell.exe", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=5)
    return {"ok": res.returncode == 0, "windows_theme": "dark" if dark else "light"}


def laptop_control(action: str, value: str = "") -> dict[str, Any]:
    """Control Windows 11 laptop hardware & OS in a single command.

    Args:
        action: One of 'get_status', 'set_volume', 'volume_up', 'volume_down', 'mute', 'unmute',
                'set_brightness', 'brightness_up', 'brightness_down', 'media_play_pause',
                'media_next', 'media_prev', 'dark_mode', 'light_mode', 'open_setting',
                'minimize_all', 'lock_screen', 'sleep_laptop', 'restart_laptop', 'shutdown_laptop'.
        value: Numeric percentage (0-100) for volume/brightness, or setting page name ('wifi', 'bluetooth', 'sound', 'display', 'battery', 'updates').
    """
    if platform.system() != "Windows":
        return {"ok": False, "error": "Laptop hardware control requires Windows."}

    act = (action or "").strip().lower()
    if act == "get_status":
        vol, muted = _read_volume()
        bright = _read_brightness()
        return {"ok": True, "volume_percent": vol, "muted": muted, "brightness_percent": bright}

    if act == "set_volume":
        try:
            target = int(float(str(value).replace("%", "").strip()))
        except ValueError:
            return {"ok": False, "error": "Please provide a volume percentage (0-100)."}
        new_vol = _set_volume(target)
        return {"ok": True, "action": "set_volume", "volume_percent": new_vol}

    if act in {"volume_up", "volume_down"}:
        cur, _ = _read_volume()
        delta = 10
        if str(value).strip().isdigit():
            delta = int(str(value).strip())
        new_vol = _set_volume(cur + delta if act == "volume_up" else cur - delta)
        return {"ok": True, "action": act, "volume_percent": new_vol}

    if act == "mute":
        muted = _set_mute(True)
        return {"ok": True, "action": "mute", "muted": muted}

    if act == "unmute":
        muted = _set_mute(False)
        return {"ok": True, "action": "unmute", "muted": muted}

    if act == "set_brightness":
        try:
            target = int(float(str(value).replace("%", "").strip()))
        except ValueError:
            return {"ok": False, "error": "Please provide a brightness percentage (0-100)."}
        return _set_brightness(target)

    if act in {"brightness_up", "brightness_down"}:
        cur = _read_brightness()
        if cur is None:
            return {"ok": False, "error": "Could not read current brightness."}
        delta = 15
        if str(value).strip().isdigit():
            delta = int(str(value).strip())
        return _set_brightness(cur + delta if act == "brightness_up" else cur - delta)

    if act in {"media_play_pause", "media_next", "media_prev"}:
        _tap_vk(_VK_CODES[act])
        return {"ok": True, "action": act}

    if act == "dark_mode":
        return _set_windows_theme(True)

    if act == "light_mode":
        return _set_windows_theme(False)

    if act == "open_setting":
        page = (value or "display").strip().lower()
        uri = _SETTINGS_URIS.get(page, f"ms-settings:{page}")
        subprocess.Popen(["cmd.exe", "/c", "start", uri], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "opened_setting": uri}

    if act == "minimize_all":
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"], timeout=4)
        return {"ok": True, "action": "minimize_all"}

    if act == "lock_screen":
        subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        return {"ok": True, "action": "lock_screen"}

    if act == "sleep_laptop":
        subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
        return {"ok": True, "action": "sleep_laptop"}

    if act == "restart_laptop":
        subprocess.Popen(["shutdown", "/r", "/t", "3"])
        return {"ok": True, "action": "restart_laptop"}

    if act == "shutdown_laptop":
        subprocess.Popen(["shutdown", "/s", "/t", "3"])
        return {"ok": True, "action": "shutdown_laptop"}

    return {"ok": False, "error": f"Unknown laptop_control action: {action}"}


def run_laptop_mode(mode_name: str) -> dict[str, Any]:
    """Execute a full multi-action Windows laptop mode in a single command.

    Args:
        mode_name: One of 'focus', 'night', 'presentation', 'coding', 'clean', 'morning'.
    """
    m = (mode_name or "").strip().lower()
    steps: list[dict[str, Any]] = []

    if m in {"focus", "study"}:
        steps.append({"step": "windows_dark_mode", **_set_windows_theme(True)})
        vol = _set_volume(15)
        steps.append({"step": "set_volume", "volume_percent": vol})
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"], timeout=4)
        steps.append({"step": "minimize_all", "ok": True})
        pending = storage.list_tasks("pending")[:3]
        return {"ok": True, "mode": "focus", "actions": steps, "top_tasks": pending}

    if m == "night":
        steps.append({"step": "windows_dark_mode", **_set_windows_theme(True)})
        steps.append({"step": "brightness", **_set_brightness(30)})
        vol = _set_volume(25)
        steps.append({"step": "set_volume", "volume_percent": vol})
        return {"ok": True, "mode": "night", "actions": steps}

    if m == "presentation":
        steps.append({"step": "brightness", **_set_brightness(90)})
        muted = _set_mute(True)
        steps.append({"step": "mute_audio", "muted": muted})
        subprocess.run(["powershell.exe", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).MinimizeAll()"], timeout=4)
        steps.append({"step": "minimize_all", "ok": True})
        return {"ok": True, "mode": "presentation", "actions": steps}

    if m in {"coding", "work", "dev"}:
        git_info = tools_files_dev.git_tool("status", ".")
        procs = tools_desktop.list_running_processes("memory", 5)
        return {
            "ok": True,
            "mode": "coding",
            "git_status": git_info.get("stdout", "").strip(),
            "top_processes": procs.get("processes", []),
        }

    if m in {"clean", "optimize"}:
        procs = tools_desktop.list_running_processes("memory", 6)
        dl_preview = tools_files_dev.organize_folder("Downloads", dry_run=True)
        return {
            "ok": True,
            "mode": "clean",
            "top_memory_processes": procs.get("processes", []),
            "downloads_org_preview_count": dl_preview.get("planned_moves", 0),
        }

    if m == "morning":
        vol, muted = _read_volume()
        bright = _read_brightness()
        pending = storage.list_tasks("pending")[:5]
        return {
            "ok": True,
            "mode": "morning",
            "volume_percent": vol,
            "muted": muted,
            "brightness_percent": bright,
            "pending_tasks": pending,
        }

    return {"ok": False, "error": f"Unknown mode '{mode_name}'. Supported: focus, night, presentation, coding, clean, morning."}
