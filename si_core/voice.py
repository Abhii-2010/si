"""Multilingual soft TTS engine: Online Edge Neural Voices + Offline Piper ONNX (Hindi & English)."""

from __future__ import annotations

import hashlib
import io
import re
import threading
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Any

import edge_tts
from piper_tts import PiperVoice, SynthesisConfig

from si_core import language, storage

PIPER_DIR = storage.DATA_DIR / "models" / "piper"

VOICE_PRESETS: dict[str, dict[str, str]] = {
    "ava": {
        "id": "ava",
        "voice": "en-US-AvaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Ava / Swara / Neerja — Warm & Soft Female (Recommended)",
        "pitch": "-2Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "emma": {
        "id": "emma",
        "voice": "en-US-EmmaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Emma — Gentle & Natural Female",
        "pitch": "-2Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "jenny": {
        "id": "jenny",
        "voice": "en-US-JennyNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Jenny — Friendly & Conversational",
        "pitch": "-1Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "sonia": {
        "id": "sonia",
        "voice": "en-GB-SoniaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Sonia — Soft British Female",
        "pitch": "-2Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "andrew": {
        "id": "andrew",
        "voice": "en-US-AndrewNeural",
        "hindi_voice": "hi-IN-MadhurNeural",
        "hinglish_voice": "en-IN-PrabhatNeural",
        "label": "Andrew / Madhur — Calm Male",
        "pitch": "-2Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "ryan": {
        "id": "ryan",
        "voice": "en-GB-RyanNeural",
        "hindi_voice": "hi-IN-MadhurNeural",
        "hinglish_voice": "en-IN-PrabhatNeural",
        "label": "Ryan — Warm British Male",
        "pitch": "-3Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
}

_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE: OrderedDict[str, tuple[bytes, str]] = OrderedDict()
_MAX_CACHE = 32

_PIPER_LOCK = threading.Lock()
_PIPER_VOICES: dict[str, PiperVoice] = {}


def is_piper_ready() -> dict[str, bool]:
    return {
        "english": (PIPER_DIR / "en_US-amy-medium.onnx").exists(),
        "hindi": (PIPER_DIR / "hi_IN-priyamvada-medium.onnx").exists(),
    }


def _get_piper_voice(model_name: str) -> PiperVoice | None:
    onnx_path = PIPER_DIR / f"{model_name}.onnx"
    if not onnx_path.exists():
        return None
    with _PIPER_LOCK:
        if model_name not in _PIPER_VOICES:
            _PIPER_VOICES[model_name] = PiperVoice.load(str(onnx_path))
        return _PIPER_VOICES[model_name]


def prepare_spoken_text(raw: str) -> str:
    text = raw.strip()
    if not text:
        return ""
    text = re.sub(r"```[\s\S]*?```", " Code screen par ready hai. " if language.detect_language(raw) != "english" else " I've placed the code on your screen. ", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"https?://\S+", "the link on your screen", text)
    text = re.sub(r"^\s*#{1,4}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_~>|]", "", text)
    text = text.replace("°C", " degrees Celsius").replace("°F", " degrees Fahrenheit")
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", text)
    text = text.replace(" · ", ", ").replace(" — ", ", ").replace(" / ", " or ")
    text = re.sub(r"\n{2,}", ". ", text)
    text = re.sub(r"\n+", ", ", text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return text[:1100]


def _format_rate(speed: float) -> str:
    clamped = max(0.75, min(1.25, float(speed)))
    pct = round((clamped - 1.0) * 100)
    return f"{pct:+d}%"


def _resolve_voice_language(text: str, voice_language_pref: str) -> str:
    pref = (voice_language_pref or "auto").strip().lower()
    if pref in {"english", "hindi", "hinglish"}:
        return pref
    return language.detect_language(text)


def synthesize_piper_offline(text: str, voice_lang: str, speed: float = 0.94, preset_id: str = "ava") -> bytes:
    """Synthesize offline WAV audio via Piper ONNX for Hindi, English, or Hinglish."""
    preset = VOICE_PRESETS.get(preset_id, VOICE_PRESETS["ava"])
    model_name = preset["piper_hi"] if voice_lang == "hindi" else preset["piper_en"]
    pvoice = _get_piper_voice(model_name)
    if pvoice is None:
        return b""

    length_scale = max(0.75, min(1.35, 1.0 / max(0.75, min(1.25, float(speed)))))
    syn_cfg = SynthesisConfig(
        length_scale=length_scale,
        noise_scale=0.667,
        noise_w_scale=0.8,
        normalize_audio=True,
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        pvoice.synthesize_wav(text, wf, syn_config=syn_cfg)
    return buf.getvalue()


async def synthesize_speech(
    text: str,
    voice_id: str = "ava",
    speed: float = 0.94,
    voice_language: str = "auto",
    prefer_offline: bool = False,
) -> tuple[bytes, str]:
    """Synthesize speech returning (audio_bytes, mime_type). Uses Edge Neural online and Piper ONNX offline."""
    spoken = prepare_spoken_text(text)
    if not spoken:
        return b"", "audio/mpeg"

    preset = VOICE_PRESETS.get(voice_id.strip().lower(), VOICE_PRESETS["ava"])
    v_lang = _resolve_voice_language(spoken, voice_language)
    if v_lang == "hindi":
        edge_voice = preset["hindi_voice"]
    elif v_lang == "hinglish":
        edge_voice = preset["hinglish_voice"]
    else:
        edge_voice = preset["voice"]

    rate_str = _format_rate(speed)
    pitch_str = preset["pitch"]
    mode_tag = "piper" if prefer_offline else "edge"
    cache_key = hashlib.sha256(f"{mode_tag}|{edge_voice}|{v_lang}|{rate_str}|{pitch_str}|{spoken}".encode("utf-8")).hexdigest()

    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached:
            _TTS_CACHE.move_to_end(cache_key)
            return cached

    if not prefer_offline:
        try:
            comm = edge_tts.Communicate(text=spoken, voice=edge_voice, rate=rate_str, pitch=pitch_str)
            chunks: list[bytes] = []
            async for msg in comm.stream():
                if msg.get("type") == "audio":
                    chunks.append(msg["data"])
            audio_bytes = b"".join(chunks)
            if audio_bytes:
                with _TTS_CACHE_LOCK:
                    _TTS_CACHE[cache_key] = (audio_bytes, "audio/mpeg")
                    _TTS_CACHE.move_to_end(cache_key)
                    while len(_TTS_CACHE) > _MAX_CACHE:
                        _TTS_CACHE.popitem(last=False)
                return audio_bytes, "audio/mpeg"
        except Exception:
            pass

    # Offline Piper ONNX fallback (works 100% without internet for Hindi + English)
    wav_bytes = synthesize_piper_offline(spoken, voice_lang=v_lang, speed=speed, preset_id=preset["id"])
    if wav_bytes:
        with _TTS_CACHE_LOCK:
            _TTS_CACHE[cache_key] = (wav_bytes, "audio/wav")
            _TTS_CACHE.move_to_end(cache_key)
            while len(_TTS_CACHE) > _MAX_CACHE:
                _TTS_CACHE.popitem(last=False)
        return wav_bytes, "audio/wav"

    return b"", "audio/mpeg"


def list_voice_presets() -> list[dict[str, str]]:
    return [{"id": v["id"], "label": v["label"]} for v in VOICE_PRESETS.values()]
