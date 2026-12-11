"""Proactive intelligence engine: detects patterns, unfinished tasks, and system alerts."""

from __future__ import annotations

from collections import Counter
from typing import Any

from si_core import connectivity, storage


def generate_proactive_insights(telemetry: dict[str, Any] | None = None) -> list[dict[str, str]]:
    """Inspect tasks, recent activity, user messages, and telemetry for actionable suggestions."""
    insights: list[dict[str, str]] = []

    pending = storage.list_tasks("pending")
    high_pri = [t for t in pending if t.get("priority") == "high"]
    if high_pri:
        insights.append(
            {
                "type": "task",
                "title": f"{len(high_pri)} high-priority task(s) waiting",
                "detail": f"Top priority: #{high_pri[0]['id']} {high_pri[0]['title']}",
                "suggested_prompt": f"Help me complete task #{high_pri[0]['id']}: {high_pri[0]['title']}",
            }
        )

    if telemetry:
        if telemetry.get("memory_percent", 0) >= 88:
            insights.append(
                {
                    "type": "warning",
                    "title": f"High RAM usage ({telemetry['memory_percent']}%)",
                    "detail": "Memory pressure may slow builds or browsers. Inspect top memory processes?",
                    "suggested_prompt": "Check top memory-consuming running processes and suggest optimizations.",
                }
            )
        if telemetry.get("disk_percent", 0) >= 88:
            insights.append(
                {
                    "type": "warning",
                    "title": f"Low disk space ({telemetry.get('disk_free_gb')} GB free)",
                    "detail": "Clean up Downloads or temporary artifacts.",
                    "suggested_prompt": "Scan my Downloads folder in dry-run mode and show large files.",
                }
            )

    # Detect repeated user prompts -> suggest saving as a 1-click Routine
    msgs = [m["text"].strip() for m in storage.get_messages(limit=40) if m.get("sender") == "user"]
    counts = Counter(m.lower() for m in msgs if len(m) > 8)
    existing_prompts = {r["prompt"].strip().lower() for r in storage.list_routines()}
    for phrase, cnt in counts.most_common(2):
        if cnt >= 2 and phrase not in existing_prompts:
            insights.append(
                {
                    "type": "automation",
                    "title": "Repeated workflow detected",
                    "detail": f"You ran '{phrase[:48]}' {cnt} times. Save it as a 1-click routine?",
                    "suggested_prompt": f"Create a new routine for this repeated workflow: {phrase}",
                }
            )
            break

    conn = connectivity.get_connectivity_status()
    models = [m["name"] for m in conn.get("installed_models", []) if m.get("name")]
    if conn.get("ollama_online") and models:
        insights.append(
            {
                "type": "model",
                "title": f"Local Ollama active ({len(models)} model(s))",
                "detail": f"Available locally: {', '.join(models[:3])}",
                "suggested_prompt": "",
            }
        )

    return insights[:4]
