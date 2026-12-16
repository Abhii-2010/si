"""Bounded resource governance: worker pools, provider concurrency limits, and RAM/VRAM scheduling."""

from __future__ import annotations

import contextlib
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Iterator

import psutil

from si_core import connectivity

CHAT_MAX_WORKERS = 4
BG_MAX_WORKERS = 3
TOOL_MAX_WORKERS = 4

OLLAMA_MAX_CONCURRENT = 1
GEMINI_MAX_CONCURRENT = 3
COMPAT_MAX_CONCURRENT = 2

CHAT_POOL = ThreadPoolExecutor(max_workers=CHAT_MAX_WORKERS, thread_name_prefix="si-chat")
BACKGROUND_POOL = ThreadPoolExecutor(max_workers=BG_MAX_WORKERS, thread_name_prefix="si-bg")
TOOL_POOL = ThreadPoolExecutor(max_workers=TOOL_MAX_WORKERS, thread_name_prefix="si-tool")

_OLLAMA_SEM = threading.BoundedSemaphore(value=OLLAMA_MAX_CONCURRENT)
_GEMINI_SEM = threading.BoundedSemaphore(value=GEMINI_MAX_CONCURRENT)
_COMPAT_SEM = threading.BoundedSemaphore(value=COMPAT_MAX_CONCURRENT)

_COUNT_LOCK = threading.Lock()
_ACTIVE_SLOTS: dict[str, int] = {"ollama": 0, "gemini": 0, "openai_compat": 0}
_QUEUE_REJECTS = 0


def submit_chat_worker(fn: Any, *args: Any, **kwargs: Any) -> Future[Any]:
    return CHAT_POOL.submit(fn, *args, **kwargs)


def submit_background(fn: Any, *args: Any, **kwargs: Any) -> Future[Any]:
    return BACKGROUND_POOL.submit(fn, *args, **kwargs)


def submit_tool(fn: Any, *args: Any, **kwargs: Any) -> Future[Any]:
    return TOOL_POOL.submit(fn, *args, **kwargs)


def _sem_for_provider(provider: str) -> tuple[str, threading.BoundedSemaphore]:
    p = (provider or "").strip().lower()
    if p == "gemini":
        return "gemini", _GEMINI_SEM
    if p in {"openai_compat", "compat"}:
        return "openai_compat", _COMPAT_SEM
    return "ollama", _OLLAMA_SEM


@contextlib.contextmanager
def acquire_provider_slot(provider: str, *, timeout_sec: float = 15.0) -> Iterator[bool]:
    """Acquire a bounded concurrency slot for Ollama (1), Gemini (3), or Compat (2) inference."""
    global _QUEUE_REJECTS
    key, sem = _sem_for_provider(provider)
    acquired = sem.acquire(timeout=max(0.1, float(timeout_sec)))
    if not acquired:
        with _COUNT_LOCK:
            _QUEUE_REJECTS += 1
        raise TimeoutError(f"Resource busy: timed out waiting for '{key}' concurrency slot after {timeout_sec}s.")
    with _COUNT_LOCK:
        _ACTIVE_SLOTS[key] = _ACTIVE_SLOTS.get(key, 0) + 1
    try:
        yield True
    finally:
        with _COUNT_LOCK:
            _ACTIVE_SLOTS[key] = max(0, _ACTIVE_SLOTS.get(key, 1) - 1)
        try:
            sem.release()
        except ValueError:
            pass


def check_local_model_capacity(
    model_name: str = "",
    connectivity_snapshot: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Inspect RAM and RTX 4GB-class VRAM budget before scheduling heavy local Ollama inference."""
    vm = psutil.virtual_memory()
    ram_avail_gb = round(vm.available / (1024**3), 2)
    ram_total_gb = round(vm.total / (1024**3), 2)
    ram_percent = round(float(vm.percent), 1)

    snap = connectivity_snapshot if connectivity_snapshot is not None else {}
    gpu = snap.get("gpu") if isinstance(snap, dict) else None
    if gpu is None and connectivity_snapshot is None:
        gpu = connectivity.get_gpu_telemetry()

    vram_free_mb: int | None = None
    vram_total_mb: int | None = None
    if isinstance(gpu, dict):
        used = int(gpu.get("vram_used_mb", 0) or 0)
        total = int(gpu.get("vram_total_mb", 0) or 0)
        if total > 0:
            vram_total_mb = total
            vram_free_mb = max(0, total - used)

    loaded_models = [str(m).lower() for m in (snap.get("loaded_models") or [])] if isinstance(snap, dict) else []
    already_loaded = bool(model_name and model_name.lower() in loaded_models)

    ram_critical = ram_percent >= 92.0 or ram_avail_gb < 1.25
    vram_tight = vram_total_mb is not None and vram_free_mb is not None and (vram_total_mb <= 4608 and vram_free_mb < 900) and not already_loaded

    allow_heavy = not ram_critical
    degraded_reason = ""
    if ram_critical:
        degraded_reason = f"High RAM pressure ({ram_percent}% used, {ram_avail_gb} GB free); defer heavy local model."
    elif vram_tight:
        degraded_reason = f"Low VRAM headroom ({vram_free_mb}/{vram_total_mb} MB free); prefer already-loaded or compact model."

    return {
        "ram_percent": ram_percent,
        "ram_available_gb": ram_avail_gb,
        "ram_total_gb": ram_total_gb,
        "vram_free_mb": vram_free_mb,
        "vram_total_mb": vram_total_mb,
        "already_loaded": already_loaded,
        "ram_pressure": "critical" if ram_critical else ("elevated" if ram_percent >= 82.0 else "normal"),
        "vram_pressure": "tight" if vram_tight else "normal",
        "allow_heavy_local_model": allow_heavy,
        "recommended_cpu_only_or_compact": bool(ram_critical or vram_tight),
        "reason": degraded_reason or "Resources healthy",
    }


def get_resource_status() -> dict[str, Any]:
    """Snapshot of active bounded concurrency slots and RAM/VRAM capacity."""
    with _COUNT_LOCK:
        active = dict(_ACTIVE_SLOTS)
        rejects = _QUEUE_REJECTS
    cap = check_local_model_capacity()
    return {
        "pool_limits": {
            "chat_workers": CHAT_MAX_WORKERS,
            "background_workers": BG_MAX_WORKERS,
            "tool_workers": TOOL_MAX_WORKERS,
            "ollama_max_concurrent": OLLAMA_MAX_CONCURRENT,
            "gemini_max_concurrent": GEMINI_MAX_CONCURRENT,
            "compat_max_concurrent": COMPAT_MAX_CONCURRENT,
        },
        "active_provider_slots": active,
        "slot_timeouts": rejects,
        "capacity": cap,
    }
