"""Offline multilingual Speech-to-Text powered by Whisper.cpp (pywhispercpp)."""

from __future__ import annotations

import io
import threading
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
from pywhispercpp.model import Model

from si_core import language, storage

WHISPER_DIR = storage.DATA_DIR / "models" / "whisper"
_MODEL_LOCK = threading.Lock()
_WHISPER_MODEL: Model | None = None

_MULTILINGUAL_PROMPT = (
    "Namaste, hello! Open VS Code aur project run karo. "
    "Meri latest PDF file find kar. Is code ko debug karo aur errors fix kar do. "
    "Check system telemetry, Chrome, YouTube, Hindi, English, Hinglish."
)


def is_whisper_ready() -> bool:
    return (WHISPER_DIR / "ggml-base.bin").exists()


def _get_model() -> Model:
    global _WHISPER_MODEL
    with _MODEL_LOCK:
        if _WHISPER_MODEL is None:
            WHISPER_DIR.mkdir(parents=True, exist_ok=True)
            _WHISPER_MODEL = Model("base", models_dir=str(WHISPER_DIR), print_progress=False)
        return _WHISPER_MODEL


def _wav_bytes_to_float32(wav_bytes: bytes) -> np.ndarray:
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        n_channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        raw_frames = wf.readframes(wf.getnframes())

    if sampwidth == 2:
        audio = np.frombuffer(raw_frames, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw_frames, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sampwidth} bytes")

    if n_channels > 1:
        audio = audio.reshape(-1, n_channels).mean(axis=1)

    if framerate != 16000 and len(audio) > 0:
        # Linear resample to 16kHz expected by Whisper.cpp
        new_len = int(round(len(audio) * (16000.0 / framerate)))
        x_old = np.linspace(0.0, 1.0, len(audio), endpoint=False)
        x_new = np.linspace(0.0, 1.0, max(1, new_len), endpoint=False)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)

    return audio.astype(np.float32)


def transcribe_wav_bytes(
    wav_bytes: bytes,
    recognition_language: str = "auto",
    session_id: str = "default",
) -> dict[str, Any]:
    """Transcribe 16kHz mono WAV bytes offline via Whisper.cpp supporting English, Hindi, and Hinglish."""
    t0 = time.time()
    audio_np = _wav_bytes_to_float32(wav_bytes)
    if len(audio_np) < 800:  # < 50ms
        return {"ok": True, "text": "", "detected_lang": "english", "ms": 0}

    lang_pref = (recognition_language or "auto").strip().lower()
    whisper_lang = ""
    if lang_pref == "english":
        whisper_lang = "en"
    elif lang_pref == "hindi":
        whisper_lang = "hi"
    elif lang_pref == "hinglish":
        # Auto-detect with Hinglish initial prompt preserves mixed Hindi+English cleanly
        whisper_lang = ""

    model = _get_model()
    with _MODEL_LOCK:
        kwargs: dict[str, Any] = {"initial_prompt": _MULTILINGUAL_PROMPT}
        if whisper_lang:
            kwargs["language"] = whisper_lang
        segments = model.transcribe(audio_np, **kwargs)

    text = " ".join(seg.text.strip() for seg in segments if getattr(seg, "text", "").strip()).strip()
    detected = language.detect_language(text, session_id=session_id) if text else "english"
    return {
        "ok": True,
        "text": text,
        "detected_lang": detected,
        "engine": "whisper.cpp (base)",
        "ms": int((time.time() - t0) * 1000),
    }
