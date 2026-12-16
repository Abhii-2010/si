"""Intelligent Hybrid Model Router across Local Ollama/Qwen, Gemini Cloud, and OpenAI-compatible providers."""

from __future__ import annotations

import os
import re
from typing import Any

from si_core import connectivity, privacy, resources, storage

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
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:please|kindly|can you|could you|abhi|jaldi|zara|mera|meri|mere)\s+)*(?:open|launch|start|run)\s+.+$|"
    r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:mera|meri|mere|please|abhi|jaldi|zara)\s+)*.+\s+(?:ko\s+)?(?:kholo|khol\s+do|khol|chalao|chala\s+do|start\s+karo|start\s+kar)[.!?]*$",
    re.IGNORECASE,
)
_LOCAL_OP_RE = re.compile(
    r"\b(open|launch|start|close|click|mouse|type|press|hotkey|scroll|window|minimize|maximize|focus|"
    r"file|folder|dir|downloads|desktop|documents|move|copy|rename|organize|delete|clipboard|"
    r"volume|mute|unmute|awaz|brightness|dim|music|song|gaana|pause|play|next|lock|sleep|wifi|bluetooth|dark mode|light mode|night mode|focus mode|presentation|"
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
    # Prefer custom tuned si-operator, then qwen3.5:4b, then qwen3:4b
    for preferred in ("si-operator:latest", "qwen3.5:4b", "qwen3:4b"):
        if preferred in installed_names:
            return preferred
    for name in installed_names:
        if "si-operator" in name.lower() or "qwen" in name.lower():
            return name
    if installed_names:
        return installed_names[0]
    if configured_local and configured_local != "auto":
        return configured_local
    env_local = os.getenv("OLLAMA_MODEL", "si-operator:latest").strip()
    return env_local if env_local and env_local != "auto" else "si-operator:latest"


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
    privacy_policy = prefs.get("privacy_policy", "strict")
    priv = privacy.classify_prompt_privacy(prompt, policy=privacy_policy)
    cloud_allowed = bool(priv["cloud_allowed"])

    def _cloud_candidates(chain: list[str]) -> list[dict[str, str]]:
        if not gemini_ok or not cloud_allowed:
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
        cap = resources.check_local_model_capacity(local_model, conn)
        chosen = local_model
        if cap.get("recommended_cpu_only_or_compact"):
            loaded = [str(m) for m in (conn.get("loaded_models") or []) if m]
            if loaded and chosen not in loaded:
                chosen = loaded[0]
            else:
                installed = sorted(
                    (m for m in (conn.get("installed_models") or []) if isinstance(m, dict) and m.get("name")),
                    key=lambda m: float(m.get("size_gb") or 99.0),
                )
                if installed and float(installed[0].get("size_gb") or 99.0) <= 3.5:
                    chosen = str(installed[0]["name"])
        return [{"provider": "ollama", "model": chosen}]

    def _compat_candidates() -> list[dict[str, str]]:
        if not compat_ok or not compat_model:
            return []
        is_local_endpoint = "127.0.0.1" in prefs.get("openai_compat_url", "") or "localhost" in prefs.get("openai_compat_url", "")
        if not cloud_allowed and not is_local_endpoint:
            return []
        return [{"provider": "openai_compat", "model": compat_model}]

    targets: list[dict[str, str]] = []

    def _finish(reason: str) -> dict[str, Any]:
        primary = f"{targets[0]['provider']}:{targets[0]['model']}" if targets else "none"
        return {
            "intent": intent,
            "mode": mode,
            "targets": targets,
            "privacy": priv,
            "routing_explanation": f"{priv['explanation']} Route({intent}, mode={mode}) -> {primary}. {reason}".strip(),
        }

    # Privacy strict lock: never send local-only / blocked sensitive prompts to cloud
    if not cloud_allowed:
        targets.extend(_local_candidates())
        targets.extend(_compat_candidates())
        return _finish("Enforced local-only execution due to privacy classification.")

    # Explicit per-request override from UI / voice selector
    if preferred_model.startswith("ollama:"):
        m = preferred_model.split(":", 1)[1]
        if ollama_ok:
            targets.append({"provider": "ollama", "model": m})
        if mode != "local":
            targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        return _finish("User pinned Ollama model.")

    if preferred_model and preferred_model not in {"auto", "local"} and not preferred_model.startswith("ollama:"):
        cloud_chain = GEMINI_CODING_CHAIN if intent == "coding" else (GEMINI_FAST_CHAIN if intent in {"simple", "local_op", "app_launch"} else GEMINI_CLOUD_CHAIN)
        targets.extend(_cloud_candidates(cloud_chain))
        targets.extend(_local_candidates())
        targets.extend(_compat_candidates())
        return _finish(f"User pinned cloud model '{preferred_model}'.")

    # Explicit Local-Only mode (never routes to cloud)
    if mode == "local" or preferred_model == "local" or pref_provider == "ollama":
        targets.extend(_local_candidates())
        if mode != "local" and pref_provider != "ollama":
            targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        return _finish("Local mode active.")

    # Explicit Custom OpenAI-compatible provider
    if pref_provider == "openai_compat":
        targets.extend(_compat_candidates())
        targets.extend(_cloud_candidates(GEMINI_CLOUD_CHAIN))
        targets.extend(_local_candidates())
        return _finish("Custom OpenAI-compatible provider prioritized.")

    # Explicit Cloud-Preferred mode (falls back to Local Qwen on failure/unavailability)
    if mode == "cloud" or pref_provider == "gemini":
        cloud_chain = GEMINI_CODING_CHAIN if intent == "coding" else (GEMINI_FAST_CHAIN if intent == "simple" else GEMINI_CLOUD_CHAIN)
        targets.extend(_cloud_candidates(cloud_chain))
        targets.extend(_local_candidates())
        return _finish("Cloud-preferred mode with local fallback.")

    # AUTOMATIC CLOUD-FIRST + OFFLINE FALLBACK ROUTING:
    if not gemini_ok:
        targets.extend(_local_candidates())
        targets.extend(_compat_candidates())
        return _finish("Gemini unavailable; routed to local Ollama.")

    cloud_chain = (
        GEMINI_CODING_CHAIN
        if intent == "coding"
        else (GEMINI_FAST_CHAIN if intent in {"simple", "local_op", "app_launch"} else GEMINI_CLOUD_CHAIN)
    )
    targets.extend(_cloud_candidates(cloud_chain))
    targets.extend(_local_candidates())
    targets.extend(_compat_candidates())
    return _finish("Automatic Gemini-first routing with local Ollama fallback.")


def classify_route(
    prompt: str,
    preferred_model: str = "auto",
    conn_status: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Classify prompt route tier and execution plan (backward-compatible helper)."""
    plan = build_execution_plan(prompt=prompt, preferred_model=preferred_model, conn_status=conn_status)
    return {
        "tier": plan["intent"],
        "intent": plan["intent"],
        "mode": plan["mode"],
        "targets": plan["targets"],
        "plan": plan,
    }


def list_all_selectable_models(conn_status: dict[str, Any] | None = None) -> list[str]:
    conn = conn_status or connectivity.get_connectivity_status()
    base = [
        "auto",
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.6-flash",
        "gemini-3.7-flash",
        "gemini-3.8-flash",
        "local",
    ]
    for m in conn.get("installed_models", []):
        name = m.get("name", "")
        if name:
            tag = f"ollama:{name}"
            if tag not in base:
                base.append(tag)
    return base


def _resolve_model_alias(raw_target: str, conn: dict[str, Any]) -> str:
    """Resolve user-friendly or partial model names to canonical selectable model tags."""
    clean = re.sub(r"\s+", " ", (raw_target or "").strip().lower()).strip("`'\".,!?")
    if not clean or clean in {"auto", "automatic", "smart", "default", "hybrid"}:
        return "auto"
    if clean in {"local", "offline", "ollama"}:
        return "local"
    if clean in {"cloud", "gemini", "flash lite", "fast", "quick"}:
        return "gemini-3.5-flash-lite"

    selectable = list_all_selectable_models(conn)
    if clean in [s.lower() for s in selectable]:
        for s in selectable:
            if s.lower() == clean:
                return s

    installed = [m.get("name", "") for m in conn.get("installed_models", []) if m.get("name")]
    # Match exact or partial Ollama model names (e.g. "qwen3:4b", "si-operator")
    bare = clean[7:] if clean.startswith("ollama:") else clean
    for inst in installed:
        if inst.lower() == bare or inst.lower().split(":")[0] == bare:
            return f"ollama:{inst}"
    for inst in installed:
        if bare in inst.lower():
            return f"ollama:{inst}"
    if clean.startswith("ollama:"):
        return clean

    # Match partial Gemini names (e.g. "3.5 flash", "3.5-flash-lite", "3.6 flash")
    slug = bare.replace(" ", "-")
    for s in selectable:
        if not s.startswith("ollama:") and s not in {"auto", "local"}:
            if slug == s.lower() or slug in s.lower() or f"gemini-{slug}" == s.lower():
                return s

    return raw_target.strip()


def switch_active_model(target: str) -> dict[str, Any]:
    """Switch the persistent active model/routing mode cleanly and return updated routing info."""
    conn = connectivity.get_connectivity_status()
    canonical = _resolve_model_alias(target, conn)
    env_updates: dict[str, str] = {"SI_MODEL": canonical}

    if canonical == "auto":
        storage.set_preference("operation_mode", "automatic")
        storage.set_preference("preferred_provider", "auto")
        storage.set_preference("cloud_model", "auto")
        storage.set_preference("local_model", "auto")
    elif canonical == "local":
        storage.set_preference("operation_mode", "local")
        storage.set_preference("preferred_provider", "ollama")
    elif canonical.startswith("ollama:"):
        local_name = canonical.split(":", 1)[1]
        storage.set_preference("operation_mode", "local")
        storage.set_preference("preferred_provider", "ollama")
        storage.set_preference("local_model", local_name)
        env_updates["OLLAMA_MODEL"] = local_name
    else:
        storage.set_preference("operation_mode", "automatic")
        storage.set_preference("preferred_provider", "gemini")
        storage.set_preference("cloud_model", canonical)

    os.environ.update(env_updates)
    plan = build_execution_plan("status check", preferred_model=canonical, conn_status=conn)
    prefs = storage.get_preferences()
    first = plan["targets"][0] if plan["targets"] else {"provider": "offline", "model": "offline-operator"}
    return {
        "ok": True,
        "selected_model": canonical,
        "preferred_model": canonical,
        "active_provider": first["provider"],
        "model": first["model"],
        "operation_mode": prefs.get("operation_mode", "automatic"),
        "preferred_provider": prefs.get("preferred_provider", "auto"),
        "local_model": prefs.get("local_model", "auto"),
        "cloud_model": prefs.get("cloud_model", "auto"),
        "available_models": list_all_selectable_models(conn),
        "env_updates": env_updates,
    }
