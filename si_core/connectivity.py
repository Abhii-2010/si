"""Real-time connectivity, provider health, installed model discovery, and GPU/CPU monitor."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
import urllib.request
from typing import Any

from si_core import storage

_LOCK = threading.Lock()
_LAST_CHECK: dict[str, Any] = {
    "ts": 0.0,
    "internet_online": True,
    "gemini_available": False,
    "gemini_status": "unchecked",
    "gemini_error": "",
    "ollama_online": False,
    "ollama_base_url": "http://127.0.0.1:11434/v1",
    "installed_models": [],
    "loaded_models": [],
    "openai_compat_available": False,
    "gpu": None,
}
_SIMULATED_OVERRIDES: dict[str, bool | None] = {
    "internet_online": None,
    "gemini_available": None,
    "ollama_online": None,
}
_REFRESHING = False
_MODEL_COOLDOWNS: dict[str, float] = {}


def mark_model_cooldown(model_name: str, seconds: float = 120.0) -> None:
    with _LOCK:
        _MODEL_COOLDOWNS[model_name] = time.time() + seconds


def is_model_cooled_down(model_name: str) -> bool:
    with _LOCK:
        until = _MODEL_COOLDOWNS.get(model_name, 0.0)
        return time.time() < until


def set_test_overrides(
    internet_online: bool | None = None,
    gemini_available: bool | None = None,
    ollama_online: bool | None = None,
) -> None:
    """Allow automated verification of offline / outage scenarios without altering real network."""
    with _LOCK:
        _SIMULATED_OVERRIDES["internet_online"] = internet_online
        _SIMULATED_OVERRIDES["gemini_available"] = gemini_available
        _SIMULATED_OVERRIDES["ollama_online"] = ollama_online
        _LAST_CHECK["ts"] = 0.0


def _ollama_root_from_v1(v1_url: str) -> str:
    clean = (v1_url or "http://127.0.0.1:11434/v1").strip().rstrip("/")
    if clean.endswith("/v1"):
        clean = clean[:-3]
    return clean


def check_internet(timeout: float = 0.6) -> bool:
    for host, port in (("generativelanguage.googleapis.com", 443), ("1.1.1.1", 443)):
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def refresh_network_fast(max_age_sec: float = 3.0) -> dict[str, Any]:
    """Quickly verify network/Gemini reachability when cache is older than max_age_sec."""
    now = time.time()
    with _LOCK:
        overrides = dict(_SIMULATED_OVERRIDES)
        has_initial = _LAST_CHECK["ts"] > 0.0
        age = now - _LAST_CHECK["ts"]

    if not has_initial:
        return get_connectivity_status(force=True)
    if age < max_age_sec:
        with _LOCK:
            return dict(_LAST_CHECK)

    online = check_internet(timeout=0.55) if overrides["internet_online"] is None else bool(overrides["internet_online"])
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    has_key = bool(gemini_key and gemini_key != "your_gemini_api_key_here" and len(gemini_key) >= 8)

    with _LOCK:
        _LAST_CHECK["internet_online"] = online
        if overrides["gemini_available"] is not None:
            _LAST_CHECK["gemini_available"] = bool(overrides["gemini_available"]) and online
        elif not online:
            _LAST_CHECK["gemini_available"] = False
            _LAST_CHECK["gemini_status"] = "offline"
            _LAST_CHECK["gemini_error"] = "No internet connectivity"
        elif has_key and _LAST_CHECK.get("gemini_status") in {"offline", "no_key", "unchecked", "degraded"}:
            _LAST_CHECK["gemini_available"] = True
            _LAST_CHECK["gemini_status"] = "ready"
            _LAST_CHECK["gemini_error"] = ""
        _LAST_CHECK["ts"] = time.time()
        return dict(_LAST_CHECK)


def check_ollama(v1_url: str = "http://127.0.0.1:11434/v1") -> dict[str, Any]:
    root = _ollama_root_from_v1(v1_url)
    installed: list[dict[str, Any]] = []
    loaded: list[str] = []
    try:
        with urllib.request.urlopen(f"{root}/api/tags", timeout=0.8) as r:
            data = json.loads(r.read().decode("utf-8"))
        for m in data.get("models", []):
            details = m.get("details", {}) or {}
            size_bytes = int(m.get("size", 0) or 0)
            installed.append(
                {
                    "name": m.get("name", ""),
                    "size_gb": round(size_bytes / (1024**3), 2),
                    "family": details.get("family", ""),
                    "parameter_size": details.get("parameter_size", ""),
                    "quantization": details.get("quantization_level", ""),
                    "modified_at": m.get("modified_at", ""),
                }
            )
        try:
            with urllib.request.urlopen(f"{root}/api/ps", timeout=0.7) as r2:
                ps_data = json.loads(r2.read().decode("utf-8"))
            loaded = [m.get("name", "") for m in ps_data.get("models", []) if m.get("name")]
        except Exception:
            loaded = []
        return {
            "online": True,
            "root_url": root,
            "v1_url": f"{root}/v1",
            "installed_models": installed,
            "loaded_models": loaded,
        }
    except Exception as exc:
        return {
            "online": False,
            "root_url": root,
            "v1_url": f"{root}/v1",
            "installed_models": [],
            "loaded_models": [],
            "error": str(exc),
        }


def check_gemini(api_key: str, internet_online: bool, active_probe: bool = False) -> dict[str, Any]:
    if not api_key or api_key == "your_gemini_api_key_here" or len(api_key) < 8:
        return {"available": False, "status": "no_key", "error": "GEMINI_API_KEY not configured"}
    if not internet_online:
        return {"available": False, "status": "offline", "error": "No internet connectivity"}
    if not active_probe:
        return {"available": True, "status": "ready", "error": ""}

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=5000, retry_options=types.HttpRetryOptions(attempts=1)),
        )
        models = [m.name for m in client.models.list() if "gemini" in (m.name or "").lower()]
        return {
            "available": bool(models),
            "status": "online" if models else "no_models",
            "error": "" if models else "No Gemini models returned",
            "model_count": len(models),
        }
    except Exception as exc:
        return {"available": False, "status": "error", "error": str(exc)[:220]}


def get_gpu_telemetry() -> dict[str, Any] | None:
    if not shutil.which("nvidia-smi"):
        return None
    try:
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=2,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return None
        line = res.stdout.strip().splitlines()[0]
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 4:
            used = float(parts[2])
            total = float(parts[3])
            return {
                "name": parts[0],
                "util_percent": float(parts[1]),
                "vram_used_mb": round(used),
                "vram_total_mb": round(total),
                "vram_percent": round((used / total) * 100, 1) if total > 0 else 0.0,
                "temp_c": float(parts[4]) if len(parts) > 4 else None,
            }
    except Exception:
        pass
    return None


def mark_gemini_health(ok: bool, error: str = "") -> None:
    with _LOCK:
        _LAST_CHECK["gemini_available"] = ok
        _LAST_CHECK["gemini_status"] = "online" if ok else "degraded"
        _LAST_CHECK["gemini_error"] = "" if ok else error[:220]


def _refresh_snapshot_sync(probe_gemini: bool = False) -> dict[str, Any]:
    global _REFRESHING
    with _LOCK:
        overrides = dict(_SIMULATED_OVERRIDES)

    prefs = storage.get_preferences()
    ollama_v1 = prefs.get("ollama_base_url", os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434/v1"))
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    custom_url = prefs.get("openai_compat_url", os.getenv("OPENAI_COMPAT_BASE_URL", "")).strip()
    custom_key = os.getenv("OPENAI_COMPAT_API_KEY", "").strip()

    internet_online = check_internet() if overrides["internet_online"] is None else bool(overrides["internet_online"])
    ollama_info = check_ollama(ollama_v1) if overrides["ollama_online"] is None else {
        "online": bool(overrides["ollama_online"]),
        "v1_url": ollama_v1,
        "installed_models": [],
        "loaded_models": [],
        "error": "Simulated Ollama unavailable" if not overrides["ollama_online"] else "",
    }
    if overrides["gemini_available"] is not None:
        gemini_info = {
            "available": bool(overrides["gemini_available"]) and internet_online,
            "status": "online" if (overrides["gemini_available"] and internet_online) else "unavailable",
            "error": "" if (overrides["gemini_available"] and internet_online) else "Simulated Gemini unavailable",
        }
    else:
        gemini_info = check_gemini(gemini_key, internet_online, active_probe=probe_gemini)

    gpu = get_gpu_telemetry()

    snapshot = {
        "ts": time.time(),
        "internet_online": internet_online,
        "gemini_available": gemini_info["available"],
        "gemini_status": gemini_info["status"],
        "gemini_error": gemini_info.get("error", ""),
        "ollama_online": ollama_info["online"],
        "ollama_base_url": ollama_info.get("v1_url", ollama_v1),
        "installed_models": ollama_info.get("installed_models", []),
        "loaded_models": ollama_info.get("loaded_models", []),
        "ollama_error": ollama_info.get("error", ""),
        "openai_compat_available": bool(custom_url and (internet_online or "127.0.0.1" in custom_url or "localhost" in custom_url)),
        "openai_compat_url": custom_url,
        "openai_compat_has_key": bool(custom_key),
        "gpu": gpu,
    }
    with _LOCK:
        _LAST_CHECK.update(snapshot)
        _REFRESHING = False
    return snapshot


def get_connectivity_status(force: bool = False, probe_gemini: bool = False) -> dict[str, Any]:
    global _REFRESHING
    now = time.time()
    with _LOCK:
        has_initial = _LAST_CHECK["ts"] > 0.0
        age = now - _LAST_CHECK["ts"]
        if not force and not probe_gemini and has_initial:
            if age >= 5.0 and not _REFRESHING:
                _REFRESHING = True
                threading.Thread(target=_refresh_snapshot_sync, args=(False,), daemon=True).start()
            return dict(_LAST_CHECK)

    return _refresh_snapshot_sync(probe_gemini=probe_gemini)
