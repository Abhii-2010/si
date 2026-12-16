"""Multilingual soft TTS engine: Online Edge Neural Voices + Offline Piper ONNX (Hindi & English)."""

from __future__ import annotations

import hashlib
import io
import math
import re
import struct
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
        "voice": "en-US-AvaMultilingualNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Ava Velvet — Warm & Soft Multilingual (Default)",
        "pitch": "-3Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "velvet": {
        "id": "velvet",
        "voice": "en-US-EmmaMultilingualNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Emma Soft — Late-Night Soothing Whisper",
        "pitch": "-4Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "aria": {
        "id": "aria",
        "voice": "en-US-AriaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Aria Natural — Gentle Human Studio",
        "pitch": "-3Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "emma": {
        "id": "emma",
        "voice": "en-US-EmmaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Emma — Gentle & Clear Female",
        "pitch": "-3Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "jarvis": {
        "id": "jarvis",
        "voice": "en-GB-RyanNeural",
        "hindi_voice": "hi-IN-MadhurNeural",
        "hinglish_voice": "en-IN-PrabhatNeural",
        "label": "JARVIS Calm — Smooth British Operator",
        "pitch": "-4Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "andrew": {
        "id": "andrew",
        "voice": "en-US-BrianMultilingualNeural",
        "hindi_voice": "hi-IN-MadhurNeural",
        "hinglish_voice": "en-IN-PrabhatNeural",
        "label": "Brian / Madhur — Calm Human Male",
        "pitch": "-3Hz",
        "piper_en": "en_US-amy-medium",
        "piper_hi": "hi_IN-priyamvada-medium",
    },
    "sonia": {
        "id": "sonia",
        "voice": "en-GB-SoniaNeural",
        "hindi_voice": "hi-IN-SwaraNeural",
        "hinglish_voice": "en-IN-NeerjaNeural",
        "label": "Sonia — Soft British Female",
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
    """Humanize markdown/code/technical replies into warm, breathable natural speech."""
    text = raw.strip()
    if not text:
        return ""
    lang = language.detect_language(raw)
    text = re.sub(
        r"```[\s\S]*?```",
        " Code screen par ready hai. " if lang != "english" else " I've placed the code on your screen. ",
        text,
    )
    # Condense file paths so TTS speaks the filename instead of spelling backslashes
    text = re.sub(r"[A-Za-z]:\\(?:[^\\\s`'\"]+\\)+([^\\\s`'\"]+)", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"https?://\S+", "the link on your screen", text)
    text = re.sub(r"^\s*#{1,4}\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"^\s*[-*•]\s+", "", text, flags=re.MULTILINE)
    text = re.sub(r"[*_~>|✓✕⚡⚠🚀]", "", text)
    text = text.replace("°C", " degrees Celsius").replace("°F", " degrees Fahrenheit")
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"\1 percent", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*GB\b", r"\1 gigabytes", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*MB\b", r"\1 megabytes", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*KB\b", r"\1 kilobytes", text)
    text = re.sub(r"\b(\d+(?:\.\d+)?)\s*ms\b", r"\1 milliseconds", text)
    text = re.sub(r"\be\.g\.", "for example,", text, flags=re.I)
    text = re.sub(r"\bi\.e\.", "that is,", text, flags=re.I)
    text = re.sub(r"\betc\.", "and so on", text, flags=re.I)
    text = text.replace(" · ", ", ").replace(" — ", ", ").replace(" -> ", ", then ").replace(" / ", " or ")
    text = re.sub(r":\s+", ", ", text)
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


def _apply_soft_envelope_wav(wav_bytes: bytes, fade_ms: float = 22.0) -> bytes:
    """Apply subtle cosine fade-in/fade-out and gentle warmth gain to 16-bit PCM WAV."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as rf:
            params = rf.getparams()
            if params.sampwidth != 2:
                return wav_bytes
            frames = rf.readframes(params.nframes)
        n_samples = len(frames) // 2
        if n_samples < 64:
            return wav_bytes
        samples = list(struct.unpack(f"<{n_samples}h", frames))
        fade_n = min(n_samples // 4, int((params.framerate * params.nchannels * fade_ms) / 1000.0))
        for i in range(fade_n):
            gain = 0.5 * (1.0 - math.cos(math.pi * (i + 1) / fade_n))
            samples[i] = int(samples[i] * gain)
            samples[-1 - i] = int(samples[-1 - i] * gain)
        out = io.BytesIO()
        with wave.open(out, "wb") as wf:
            wf.setparams(params)
            wf.writeframes(struct.pack(f"<{n_samples}h", *[max(-32767, min(32767, s)) for s in samples]))
        return out.getvalue()
    except Exception:
        return wav_bytes


def synthesize_piper_offline(text: str, voice_lang: str, speed: float = 0.94, preset_id: str = "ava") -> bytes:
    """Synthesize smooth, softened offline WAV audio via Piper ONNX for Hindi, English, or Hinglish."""
    preset = VOICE_PRESETS.get(preset_id, VOICE_PRESETS["ava"])
    model_name = preset["piper_hi"] if voice_lang == "hindi" else preset["piper_en"]
    pvoice = _get_piper_voice(model_name)
    if pvoice is None:
        return b""

    length_scale = max(0.78, min(1.38, 1.04 / max(0.75, min(1.25, float(speed)))))
    syn_cfg = SynthesisConfig(
        length_scale=length_scale,
        noise_scale=0.45,
        noise_w_scale=0.65,
        normalize_audio=True,
    )
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        pvoice.synthesize_wav(text, wf, syn_config=syn_cfg)
    return _apply_soft_envelope_wav(buf.getvalue())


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
