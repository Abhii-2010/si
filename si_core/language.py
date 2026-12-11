"""Intelligent language detection and multilingual prompt orchestration for English, Hindi, and Hinglish."""

from __future__ import annotations

import re
import threading
from typing import Any

from si_core import storage

_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")

# High-confidence Hinglish verbs, pronouns, particles, and conversational markers
_STRONG_HINGLISH_WORDS = {
    "kholo", "khol", "karo", "kar", "karna", "kardo", "karlo", "kariye", "kijiye",
    "batao", "bata", "bataiye", "batana", "dikhao", "dikha", "likho", "likh",
    "chalao", "chala", "banao", "bana", "dhundo", "dhoondo", "dhundho",
    "samjhao", "samjha", "padho", "padh", "bhejo", "bhej", "rakho", "hatao",
    "band", "saaf", "jaldi", "abhi", "aaj", "kal", "mera", "meri", "mere",
    "mujhe", "humko", "tumko", "aap", "aapka", "kya", "kaise", "kaisa", "kaisi",
    "kyu", "kyun", "kyon", "kaun", "kahan", "kab", "kitna", "kitni", "kitne",
    "haan", "nahi", "nahin", "mat", "theek", "thik", "accha", "acha", "shukriya",
    "dhanyavaad", "namaste", "bhai", "yaar", "chahiye", "chahie", "krdo", "krna",
    "karne", "wala", "wali", "wale", "iska", "uska", "isme", "usme", "sab", "kuch",
    "ho", "gaya", "gayi", "raha", "rahi", "rahe", "dekho", "dekh", "suno", "sun",
}

_WEAK_HINGLISH_WORDS = {
    "aur", "hai", "hain", "tha", "the", "thi", "ka", "ki", "ke", "ko", "se",
    "mein", "me", "par", "pe", "tak", "bhi", "toh", "to", "hi", "na", "ne",
}

_NEUTRAL_SHORT_RE = re.compile(
    r"^(ok|okay|yes|no|yeah|yup|nope|sure|done|stop|cancel|retry|thanks|thank you|go ahead)$",
    re.IGNORECASE,
)

_SESSION_LANG_LOCK = threading.Lock()
_SESSION_LAST_LANG: dict[str, str] = {}


def detect_language(text: str, session_id: str = "default") -> str:
    """Detect 'hindi', 'hinglish', or 'english' from text while preserving session continuity."""
    clean = (text or "").strip()
    if not clean:
        with _SESSION_LANG_LOCK:
            return _SESSION_LAST_LANG.get(session_id, "english")

    devanagari_chars = len(_DEVANAGARI_RE.findall(clean))
    if devanagari_chars >= 2:
        lang = "hindi"
        with _SESSION_LANG_LOCK:
            _SESSION_LAST_LANG[session_id] = lang
        return lang

    if _NEUTRAL_SHORT_RE.match(clean):
        with _SESSION_LANG_LOCK:
            return _SESSION_LAST_LANG.get(session_id, "english")

    words = re.findall(r"[a-zA-Z]+", clean.lower())
    strong_hits = sum(1 for w in words if w in _STRONG_HINGLISH_WORDS)
    weak_hits = sum(1 for w in words if w in _WEAK_HINGLISH_WORDS)

    # Disambiguate English words like 'me', 'to', 'no', 'on', 'do' by requiring strong hits or >=2 weak hits
    if strong_hits >= 1 or weak_hits >= 2:
        lang = "hinglish"
    else:
        lang = "english"

    with _SESSION_LANG_LOCK:
        _SESSION_LAST_LANG[session_id] = lang
    return lang


def resolve_response_language(prompt: str, session_id: str = "default") -> dict[str, str]:
    """Return detected input language and target response language based on user settings."""
    prefs = storage.get_preferences()
    rec_pref = prefs.get("recognition_language", "auto").strip().lower()
    resp_pref = prefs.get("response_language", "match_user").strip().lower()

    if rec_pref in {"hindi", "hinglish", "english"}:
        detected = rec_pref
        with _SESSION_LANG_LOCK:
            _SESSION_LAST_LANG[session_id] = detected
    else:
        detected = detect_language(prompt, session_id=session_id)

    if resp_pref in {"hindi", "hinglish", "english"}:
        target = resp_pref
    else:
        target = detected

    return {"detected": detected, "target": target}


def build_language_instruction(target_lang: str) -> str:
    """Generate crisp response-style instructions for English, Hindi, or Hinglish."""
    if target_lang == "hindi":
        return (
            "Response Language & Style: Reply naturally in clear, polite Hindi (Devanagari script). "
            "Keep technical terms, file paths, and code snippets accurate, and sound warm and conversational."
        )
    if target_lang == "hinglish":
        return (
            "Response Language & Style: Reply naturally in smooth conversational Hinglish (Hindi written in English/Roman script mixed naturally with English technical terms, e.g. 'VS Code khol diya hai, ab project run kar raha hoon'). "
            "Do NOT sound like a stiff translation machine. Explain technical concepts in easy Hinglish when helpful."
        )
    return (
        "Response Language & Style: Reply in clear, warm, natural conversational English. "
        "Keep simple confirmations brief and detailed tasks structured and thorough."
    )


def extract_multilingual_app_or_url(prompt: str) -> dict[str, Any] | None:
    """Understand natural English, Hindi, and Hinglish app/site launch phrases directly."""
    clean = prompt.strip()
    # Match patterns like: "VS Code kholo", "Mera Chrome open kar", "Calculator chalao", "Open Chrome"
    m_hinglish_app = re.match(
        r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:mera|meri|mere|please|abhi|jaldi|zara)\s+)*"
        r"(vscode|vs code|code|calculator|calc|notepad|explorer|terminal|powershell|cmd|chrome|edge|paint|settings|task manager|clock|camera)"
        r"(?:\s+(?:ko|app))?\s+(?:kholo|khol\s+do|khol|open\s+karo|open\s+kar|chalao|chala\s+do|start\s+karo|start\s+kar)\.?$",
        clean,
        re.IGNORECASE,
    )
    if m_hinglish_app:
        return {"type": "app", "target": m_hinglish_app.group(1)}

    m_hinglish_url = re.match(
        r"^(?:(?:hey\s+)?si[\s,:-]*)?(?:(?:mera|please|abhi|jaldi)\s+)*"
        r"(youtube|google|github|gmail|calendar|chatgpt)"
        r"(?:\s+(?:ko))?\s+(?:kholo|khol\s+do|khol|open\s+karo|open\s+kar|chalao)\.?$",
        clean,
        re.IGNORECASE,
    )
    if m_hinglish_url:
        return {"type": "url", "target": m_hinglish_url.group(1)}

    return None
