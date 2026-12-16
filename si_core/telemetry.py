"""Shared Provider Intelligence Telemetry — captures latency, TTFT, tokens, fallbacks, and real cost."""

from __future__ import annotations

import json
import os
from typing import Any

from si_core import storage

# Optional published USD per-1M-token rates (input, output). Empty/unknown models return cost=None.
_DEFAULT_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-2.5-flash": (0.30, 2.50),
}


def _load_pricing_table() -> dict[str, tuple[float, float]]:
    table = dict(_DEFAULT_PRICING_PER_1M)
    raw = os.getenv("SI_MODEL_PRICING_JSON", "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                for model, pair in parsed.items():
                    if isinstance(pair, (list, tuple)) and len(pair) == 2:
                        table[str(model).lower()] = (float(pair[0]), float(pair[1]))
        except Exception:
            pass
    return table


def estimate_cost_usd(
    provider: str,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
) -> float | None:
    """Estimate USD cost strictly when real token counts & pricing are known (0.0 for local Ollama)."""
    if provider == "ollama":
        return 0.0
    if input_tokens is None or output_tokens is None:
        return None
    table = _load_pricing_table()
    m_low = (model or "").strip().lower()
    rates = table.get(m_low)
    if rates is None:
        return None
    in_rate, out_rate = rates
    return round((input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate, 8)


def record_provider_call(
    *,
    job_id: str = "",
    provider: str,
    model: str,
    intent: str = "",
    privacy_level: str = "normal",
    latency_ms: int = 0,
    ttft_ms: int | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    tool_calls_count: int = 0,
    tool_names: list[str] | None = None,
    success: bool = True,
    fallback_from: str = "",
    error_text: str = "",
) -> dict[str, Any]:
    cost = estimate_cost_usd(provider, model, input_tokens, output_tokens)
    return storage.insert_provider_telemetry(
        job_id=job_id,
        provider=provider,
        model=model,
        intent=intent,
        privacy_level=privacy_level,
        latency_ms=latency_ms,
        ttft_ms=ttft_ms,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        estimated_cost_usd=cost,
        tool_calls_count=tool_calls_count,
        tool_names=tool_names,
        success=success,
        fallback_from=fallback_from,
        error_text=error_text,
    )


def get_telemetry_summary(limit: int = 60) -> dict[str, Any]:
    events = storage.list_provider_telemetry(limit=limit)
    by_model: dict[str, dict[str, Any]] = {}
    fallbacks = 0
    total_reported_in = 0
    total_reported_out = 0
    tokens_reported_calls = 0

    for ev in events:
        key = f"{ev['provider']}:{ev['model']}"
        slot = by_model.setdefault(
            key,
            {
                "provider": ev["provider"],
                "model": ev["model"],
                "calls": 0,
                "successes": 0,
                "failures": 0,
                "avg_latency_ms": 0,
                "avg_ttft_ms": None,
                "_lat_sum": 0,
                "_ttft_vals": [],
                "reported_input_tokens": 0,
                "reported_output_tokens": 0,
                "estimated_cost_usd": None,
            },
        )
        slot["calls"] += 1
        if ev["success"]:
            slot["successes"] += 1
        else:
            slot["failures"] += 1
        if ev.get("fallback_from"):
            fallbacks += 1
        slot["_lat_sum"] += int(ev.get("latency_ms") or 0)
        if ev.get("ttft_ms") is not None:
            slot["_ttft_vals"].append(int(ev["ttft_ms"]))
        if ev.get("input_tokens") is not None and ev.get("output_tokens") is not None:
            tokens_reported_calls += 1
            in_t = int(ev["input_tokens"])
            out_t = int(ev["output_tokens"])
            slot["reported_input_tokens"] += in_t
            slot["reported_output_tokens"] += out_t
            total_reported_in += in_t
            total_reported_out += out_t
        if ev.get("estimated_cost_usd") is not None:
            slot["estimated_cost_usd"] = round(
                (slot["estimated_cost_usd"] or 0.0) + float(ev["estimated_cost_usd"]),
                8,
            )

    models_out: list[dict[str, Any]] = []
    for slot in by_model.values():
        c = slot["calls"]
        slot["avg_latency_ms"] = round(slot["_lat_sum"] / c) if c else 0
        ttfts = slot.pop("_ttft_vals")
        slot.pop("_lat_sum")
        slot["avg_ttft_ms"] = round(sum(ttfts) / len(ttfts)) if ttfts else None
        slot["success_rate"] = round((slot["successes"] / c) * 100, 1) if c else 100.0
        models_out.append(slot)

    return {
        "total_calls": len(events),
        "fallback_events": fallbacks,
        "tokens_reported_calls": tokens_reported_calls,
        "total_reported_input_tokens": total_reported_in if tokens_reported_calls > 0 else None,
        "total_reported_output_tokens": total_reported_out if tokens_reported_calls > 0 else None,
        "models": models_out,
        "recent": events[:20],
    }
