"""Offline Visual Intelligence: Windows WinRT OCR, screen grounding, diff verification, and screenshot privacy guard."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from si_core import privacy, storage

_SENSITIVE_WINDOW_RE = re.compile(
    r"(?:\b(?:1password|bitwarden|keepass|lastpass|keychain|credential|password|incognito|inprivate|bank|upi|wallet|seed\s+phrase)\b|\.env\b)",
    re.IGNORECASE,
)

_WINRT_OCR_PS = r"""
param([string]$ImgPath, [string]$LangTag)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
[Windows.Storage.StorageFile, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
function Await($WinRtTask, $ResultType) {
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    return $netTask.Result
}
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$eng = $null
if ($LangTag) {
    [Windows.Globalization.Language, Windows.Foundation, ContentType=WindowsRuntime] | Out-Null
    $langObj = [Windows.Globalization.Language]::new($LangTag)
    if ([Windows.Media.Ocr.OcrEngine]::IsLanguageSupported($langObj)) {
        $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langObj)
    }
}
if (-not $eng) {
    $eng = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
}
if (-not $eng) {
    @{ ok = $false; error = 'No WinRT OCR language pack installed.' } | ConvertTo-Json -Compress
    exit 0
}
$res = Await ($eng.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$linesOut = @()
foreach ($ln in $res.Lines) {
    $wordsOut = @()
    foreach ($wd in $ln.Words) {
        $r = $wd.BoundingRect
        $x = [int][Math]::Round($r.X)
        $y = [int][Math]::Round($r.Y)
        $w = [int][Math]::Round($r.Width)
        $h = [int][Math]::Round($r.Height)
        $wordsOut += @{
            text = $wd.Text
            bounds = @{
                x = $x; y = $y; width = $w; height = $h
                cx = [int]($x + ($w / 2))
                cy = [int]($y + ($h / 2))
            }
        }
    }
    $linesOut += @{ text = $ln.Text; words = $wordsOut }
}
@{
    ok = $true
    language = $eng.RecognizerLanguage.LanguageTag
    text = $res.Text
    lines = $linesOut
} | ConvertTo-Json -Depth 6 -Compress
"""


def _run_winrt_ocr(image_path: Path, language_tag: str = "") -> dict[str, Any]:
    """Execute built-in Windows.Media.Ocr offline via PowerShell WinRT projection."""
    args = [
        "powershell",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-Command",
        _WINRT_OCR_PS,
        "-ImgPath",
        str(image_path.resolve()),
        "-LangTag",
        str(language_tag or ""),
    ]
    # Wait: -Command ignores named params after inline script unless wrapped; pass via Env vars for zero injection risk.
    env_script = (
        "$ImgPath = $env:SI_OCR_IMG\n"
        "$LangTag = $env:SI_OCR_LANG\n"
        + "\n".join(_WINRT_OCR_PS.splitlines()[2:])
    )
    import os

    env = dict(os.environ)
    env["SI_OCR_IMG"] = str(image_path.resolve())
    env["SI_OCR_LANG"] = str(language_tag or "")
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", env_script],
            capture_output=True,
            text=True,
            timeout=14,
            env=env,
        )
        out = (proc.stdout or "").strip()
        if not out:
            return {"ok": False, "error": (proc.stderr or "Empty WinRT OCR output.")[:400], "text": "", "lines": []}
        data = json.loads(out)
        if not isinstance(data, dict):
            return {"ok": False, "error": "Malformed OCR JSON.", "text": "", "lines": []}
        data.setdefault("lines", [])
        data.setdefault("text", "")
        return data
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "WinRT OCR timed out after 14s.", "text": "", "lines": []}
    except Exception as exc:
        return {"ok": False, "error": f"WinRT OCR error: {exc}", "text": "", "lines": []}


def extract_screen_text(image_path: str | Path, language_tag: str = "") -> dict[str, Any]:
    """Extract text and word bounding boxes offline from a local image file."""
    target = Path(image_path)
    if not target.exists() or not target.is_file():
        return {"ok": False, "error": f"Image file not found: {target}", "text": "", "lines": []}
    res = _run_winrt_ocr(target, language_tag=language_tag)
    lines = res.get("lines") or []
    words_flat: list[dict[str, Any]] = []
    for ln in lines:
        if isinstance(ln, dict):
            for wd in ln.get("words") or []:
                if isinstance(wd, dict):
                    words_flat.append(wd)
    return {
        "ok": bool(res.get("ok")),
        "path": str(target),
        "language": res.get("language", ""),
        "text": str(res.get("text") or "").strip(),
        "lines": lines,
        "word_count": len(words_flat),
        **({"error": res["error"]} if res.get("error") else {}),
    }


def ground_text_on_screen(image_path: str | Path, query: str) -> dict[str, Any]:
    """Locate bounding boxes and centers for on-screen text offline via OCR."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "error": "query is required.", "matches": []}
    ocr = extract_screen_text(image_path)
    if not ocr.get("ok"):
        return {"ok": False, "error": ocr.get("error", "OCR failed"), "matches": []}

    q_low = q.lower()
    matches: list[dict[str, Any]] = []
    for ln in ocr.get("lines") or []:
        ln_text = str(ln.get("text") or "")
        words = list(ln.get("words") or [])
        for wd in words:
            wtxt = str(wd.get("text") or "")
            if q_low in wtxt.lower():
                bounds = wd.get("bounds") or {}
                matches.append(
                    {
                        "text": wtxt,
                        "line_text": ln_text,
                        "match_type": "exact_word" if wtxt.lower() == q_low else "word_substring",
                        "bounds": bounds,
                        "center": {"x": bounds.get("cx", 0), "y": bounds.get("cy", 0)},
                    }
                )
        if q_low in ln_text.lower() and not any(m["line_text"] == ln_text for m in matches) and words:
            xs = [int((w.get("bounds") or {}).get("x", 0)) for w in words]
            ys = [int((w.get("bounds") or {}).get("y", 0)) for w in words]
            rs = [int((w.get("bounds") or {}).get("x", 0)) + int((w.get("bounds") or {}).get("width", 0)) for w in words]
            bs = [int((w.get("bounds") or {}).get("y", 0)) + int((w.get("bounds") or {}).get("height", 0)) for w in words]
            left, top = min(xs), min(ys)
            width = max(1, max(rs) - left)
            height = max(1, max(bs) - top)
            matches.append(
                {
                    "text": ln_text,
                    "line_text": ln_text,
                    "match_type": "line_substring",
                    "bounds": {"x": left, "y": top, "width": width, "height": height, "cx": left + width // 2, "cy": top + height // 2},
                    "center": {"x": left + width // 2, "y": top + height // 2},
                }
            )
    return {
        "ok": bool(matches),
        "query": q,
        "match_count": len(matches),
        "matches": matches[:15],
        "ocr_language": ocr.get("language", ""),
        **({"error": f"Text '{query}' not found in OCR output."} if not matches else {}),
    }


def compare_screenshots(
    before_path: str | Path,
    after_path: str | Path,
    *,
    diff_threshold: float = 0.012,
    min_pixel_delta: int = 20,
    unexpected_threshold: float = 0.45,
) -> dict[str, Any]:
    """Compare two screenshots pixel-wise and detect change bounds and major unexpected UI shifts."""
    p_before = Path(before_path)
    p_after = Path(after_path)
    if not p_before.exists() or not p_after.exists():
        return {"ok": False, "error": "Both before_path and after_path must exist.", "changed": False}

    try:
        with Image.open(p_before) as im1, Image.open(p_after) as im2:
            rgb1 = im1.convert("RGB")
            rgb2 = im2.convert("RGB")
            if rgb2.size != rgb1.size:
                rgb2 = rgb2.resize(rgb1.size)
            arr1 = np.asarray(rgb1, dtype=np.int16)
            arr2 = np.asarray(rgb2, dtype=np.int16)
            delta = np.abs(arr1 - arr2)
            max_chan = delta.max(axis=2)
            changed_mask = max_chan >= int(min_pixel_delta)
            total_pixels = int(changed_mask.size) or 1
            changed_count = int(changed_mask.sum())
            changed_ratio = round(changed_count / total_pixels, 5)
            mean_diff = round(float(delta.mean()) / 255.0, 5)
            changed = changed_ratio >= float(diff_threshold)
            unexpected = changed_ratio >= float(unexpected_threshold)

            change_bbox = None
            if changed_count > 0:
                ys, xs = np.where(changed_mask)
                left = int(xs.min())
                top = int(ys.min())
                right = int(xs.max())
                bottom = int(ys.max())
                change_bbox = {
                    "left": left,
                    "top": top,
                    "width": max(1, right - left + 1),
                    "height": max(1, bottom - top + 1),
                }

            return {
                "ok": True,
                "before_path": str(p_before),
                "after_path": str(p_after),
                "changed": changed,
                "changed_pixel_ratio": changed_ratio,
                "changed_pixels": changed_count,
                "mean_diff": mean_diff,
                "unexpected_major_change": unexpected,
                "change_bbox": change_bbox,
            }
    except Exception as exc:
        return {"ok": False, "error": f"Screenshot comparison failed: {exc}", "changed": False}


def check_screenshot_cloud_permission(
    ocr_text: str,
    active_window: str = "",
    *,
    allow_cloud: bool | None = None,
) -> tuple[bool, str]:
    """Determine whether a screenshot may safely be analyzed by Gemini Vision Cloud."""
    if allow_cloud is False:
        return (False, "Cloud vision explicitly disabled for this capture; kept 100% local.")

    prefs = storage.get_preferences()
    policy = prefs.get("privacy_policy", "strict")
    if policy == "local_only":
        return (False, "Blocked cloud vision upload (privacy_policy='local_only').")

    if active_window and _SENSITIVE_WINDOW_RE.search(active_window):
        return (False, f"Blocked cloud vision upload: sensitive active window '{active_window[:60]}'.")

    combined = f"{active_window}\n{(ocr_text or '')[:3000]}"
    priv = privacy.classify_prompt_privacy(combined, policy=policy)
    if not priv.get("cloud_allowed", False):
        reasons = ", ".join(priv.get("reasons") or [priv.get("classification", "sensitive")])
        return (False, f"Blocked cloud vision upload ({priv.get('classification', 'sensitive')}: {reasons}).")
    return (True, "Cloud vision permitted under active privacy policy.")
