"""Intelligent Hybrid Model Router across Local Ollama/Qwen, Gemini Cloud, and OpenAI-compatible providers."""

from __future__ import annotations

import os
import re
from typing import Any

from si_core import connectivity, storage

_CODING_RE = re.compile(
    r"\b(code|debug|fix|error|errors|bug|python|java|c\+\+|cpp|javascript|typescript|react|vite|"
    r"npm|node|git|github|docker|container|build|test|compile|website|html|css|api|sql|refactor|architecture)\b",
    re.IGNORECASE,
)
_VISION_RE = re.compile(
    r"\b(screen|screenshot|look at my screen|what is on my screen|see my screen|analyze screen|visual|screen dekho|screen par)\b",
    re.IGNORECASE,
)
_REASONING_RE = re.compile(
    r"\b(research|compare|pdf|report|plan|architect|analyze|workflow|multi-step|briefing|summarize|explain in detail|strategy)\b",
    re.IGNORECASE,
)
_APP_LAUNCH_RE = re.compile(
    r"^(?:(?:hey\\s+)?si[\\s,:-]*)?(?:(?:please|kindly|can you|could you|abhi|jaldi|zara|mera|meri|mere)\\s+)*"
    r"(?:open|launch|start|run)\\s+.+|"
    r"^(?:(?:hey\\s+)?si[\\s,:-]*)?(?:(?:mera|meri|mere|please|abhi|jaldi|zara)\\s+)*.+\\s+(?:ko\\s+)?(?:kholo|khol\\s+do|khol|chalao|chala\\s+do|start\\s+karo|start\\s+kar)[.!?]*$",
    re.IGNORECASE,
)
_LOCAL_OP_RE = re.compile(
    r"\b(open|launch|start|close|click|mouse|type|press|hotkey|scroll|window|minimize|maximize|focus|"
    r"file|folder|dir|downloads|desktop|documents|move|copy|rename|organize|delete|clipboard|"
    r"terminal|powershell|cmd|task|reminder|note|remember|memory|telemetry|cpu|ram|disk|battery|time|date|"
    r"kholo|khol|chalao|band|dhundo|dhoondo|banao|likho|hatao|saaf|karo|kardo|karlo|batao|samjhao)\b",
    re.IGNORECASE,
)
_SIMPLE_RE = re.compile(
    r"^(hi|hey|hello|thanks|thank you|good morning|good evening|who are you|what is|define|how are you|namaste|kaise ho|kya haal|shukriya)\b",
    re.IGNORECASE,
)

GEMINI_CLOUD_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
GEMINI_CODING_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
]
GEMINI_FAST_CHAIN = [
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
]


def _pick_best_local_model(conn: dict[str, Any], configured_local: str) -> str:
    installed_names = [m["name"] for m in conn.get("installed_models", []) if m.get("name")]
    loaded_names = [m for m in conn.get("loaded_models", []) if m]
    if configured_local and configured_local != "auto":
        if not installed_names or configured_local in installed_names:
            return configured_local
    # Prefer already-loaded model to avoid cold swaps
    for lm in loaded_names:
        if lm in installed_names:
            return lm
    # Prefer qwen3.5:4b (zero thinking-leak) then qwen3:4b
    for preferred in ("qwen3.5:4b", "qwen3:4b"):
        if preferred in installed_names:
            return preferred
    for name in installed_names:
        if "qwen" in name.lower():
            return name
    return installed_names[0] if installed_names else (configured_local or "qwen3.5:4b")


def classify_task_intent(prompt: str) -> str:
    clean = prompt.strip()
    if _VISION_RE.search(clean):
        return "vision"
    if _APP_LAUNCH_RE.search(clean):
        return "app_launch"
    if _CODING_RE.search(clean):
        return "coding"
    if _REASONING_RE.search(clean) or len(clean) > 150:
        return "reasoning"
    if _LOCAL_OP_RE.search(clean):
        return "local_op"
    if _SIMPLE_RE.search(clean) or len(clean) <= 65:
        return "simple"
    return "local_op"


def build_execution_plan(
    prompt: str,
    preferred_model: str = "auto",
    conn_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return ordered provider+model candidates obeying connectivity & hybrid routing rules."""
    conn = conn_status or connectivity.get_connectivity_status()
    prefs = storage.get_preferences()

    mode = prefs.get("operation_mode", "automatic").lower()
    pref_provider = prefs.get("preferred_provider", "auto").lower()
    configured_local = prefs.get("local_model", os.getenv("OLLAMA_MODEL", "qwen3:4b")).strip()
    configured_cloud = prefs.get("cloud_model", os.getenv("SI_MODEL", "auto")).strip()
    local_model = _pick_best_local_model(conn, configured_local)

    ollama_ok = bool(conn.get("ollama_online"))
    gemini_ok = bool(conn.get("gemini_available"))
    compat_ok = bool(conn.get("openai_compat_available"))
    compat_model = prefs.get("openai_compat_model", os.getenv("OPENAI_COMPAT_MODEL", "")).strip()

    intent = classify_task_intent(prompt)

    def _cloud_candidates(chain: list[str]) -> list[dict[str, str]]:
        if not gemini_ok:
            return []
        ordered = [m for m in chain if not connectivity.is_model_cooled_down(m)] or list(chain)
        for pin in (preferred_model, configured_cloud):
            if pin and pin not in {"auto", "local", ""} and not pin.startswith("ollama:"):
                if pin in ordered:
                    ordered.remove(pin)
                ordered.insert(0, pin)
        return [{"provider": "gemini", "model": m} for m in ordered]

    def _local_candidates() -> list[dict[str, str]]:
        if not ollama_ok:
            return []
        return [{"provider": "ollama", "model": local_model}]

    def _compat_candidates() -> list[dict[str, str]]:
        if not compat_ok or not compat_model:
            return []
        return [{"provider": "openai_compat", "model": compat_model}]

    targets: list[dict[str, str]] = []

    # Explicit model override from per-request selector
    if preferred_model.startswith("ollama:"):
        m = preferred_model.split(":", 1)[1]
        if ollama_ok:
            targets.append({"provider": "ollama", "model": m})
        if mode != "local":
            targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        return {"intent": intent, "mode": mode, "targets": targets}

    # Explicit Local-Only mode (never routes to cloud)
    if mode == "local" or preferred_model == "local" or pref_provider == "ollama":
        targets.extend(_local_candidates())
        if mode != "local" and pref_provider != "ollama":
            targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        return {"intent": intent, "mode": mode, "targets": targets}

    # Explicit Custom OpenAI-compatible provider
    if pref_provider == "openai_compat":
        targets.extend(_compat_candidates())
        targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        targets.extend(_local_candidates())
        return {"intent": intent, "mode": mode, "targets": targets}

    # Explicit Cloud-Preferred mode (falls back to Local Qwen on failure/unavailability)
    if mode == "cloud" or pref_provider == "gemini":
        cloud_chain = GEMINI_CODING_CHAIN if intent == "coding" else (GEMINI_FAST_CHAIN if intent == "simple" else GEMINI_CLOUD_CHAIN)
        targets.extend(_cloud_candidates(cloud_chain))
        targets.extend(_local_candidates())
        return {"intent": intent, "mode": mode, "targets": targets}

    # AUTOMATIC HYBRID ROUTING:
    # - Offline / Gemini unavailable -> Local Qwen
    # - Simple / Local computer operations -> Local Qwen first, Gemini fallback
    # - Complex reasoning / Complex coding / Vision -> Strongest Cloud Gemini first, Local Qwen fallback
    if not gemini_ok:
        targets.extend(_local_candidates())
    elif intent == "app_launch":
        # For app launches, deterministic local execution has already handled
        # clear commands. If interpretation is still needed, ask Gemini first;
        # the actual Windows action remains the local launch_app tool.
        targets.extend(_cloud_candidates(GEMINI_FAST_CHAIN))
        targets.extend(_local_candidates())
    elif intent in {"simple", "local_op"}:
        if ollama_ok:
            targets.extend(_local_candidates())
        targets.extend(_cloud_candidates(GEMINI_FAST_CHAIN if intent == "simple" else GEMINI_CLOUD_CHAIN))
    elif intent == "coding":
        targets.extend(_cloud_candidates(GEMINI_CODING_CHAIN))
        targets.extend(_local_candidates())
    else:  # reasoning or vision
        targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        targets.extend(_local_candidates())

    return {"intent": intent, "mode": mode, "targets": targets}


def list_all_selectable_models(conn_status: dict[str, Any] | None = None) -> list[str]:
    conn = conn_status or connectivity.get_connectivity_status()
    base = [
        "auto",
        "local",
        "gemini-3.5-flash",
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.8-flash",
        "gemini-4-hydrogen",
    ]
    for m in conn.get("installed_models", []):
        name = m.get("name", "")
        if name:
            tag = f"ollama:{name}"
            if tag not in base:
                base.append(tag)
    return base
