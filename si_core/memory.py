"""Long-term persistent memory manager with duplicate detection and semantic keyword recall."""

from __future__ import annotations

import re
from typing import Any

from si_core import storage

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "in", "on", "for",
    "with", "and", "or", "my", "i", "me", "that", "this", "it", "be", "as", "at",
}


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", " ", text.lower()).strip()


def _tokens(text: str) -> set[str]:
    return {t for t in _normalize(text).split() if len(t) > 1 and t not in _STOPWORDS}


def remember(content: str, category: str = "fact", importance: int = 3) -> dict[str, Any]:
    """Store a long-term memory while detecting and merging near-duplicates."""
    clean = content.strip()
    if not clean:
        return {"ok": False, "error": "Memory content cannot be empty."}

    key_norm = " ".join(sorted(_tokens(clean)))
    new_toks = _tokens(clean)
    existing = storage.list_memories(limit=200)

    for mem in existing:
        if mem["key_norm"] == key_norm or mem["content"].strip().lower() == clean.lower():
            updated = storage.insert_or_update_memory(
                category=category or mem["category"],
                key_norm=key_norm,
                content=clean,
                importance=max(int(importance), int(mem["importance"])),
                existing_id=mem["id"],
            )
            return {"ok": True, "deduplicated": True, "memory": updated}

        old_toks = _tokens(mem["content"])
        if new_toks and old_toks:
            jaccard = len(new_toks & old_toks) / len(new_toks | old_toks)
            if jaccard >= 0.78:
                updated = storage.insert_or_update_memory(
                    category=category or mem["category"],
                    key_norm=key_norm,
                    content=clean,
                    importance=max(int(importance), int(mem["importance"])),
                    existing_id=mem["id"],
                )
                return {"ok": True, "deduplicated": True, "memory": updated}

    created = storage.insert_or_update_memory(
        category=category,
        key_norm=key_norm,
        content=clean,
        importance=importance,
    )
    return {"ok": True, "deduplicated": False, "memory": created}


def recall(query: str = "", category: str = "", limit: int = 8) -> list[dict[str, Any]]:
    """Retrieve the most relevant memories for a query based on token overlap, importance, and recency."""
    memories = storage.list_memories(category=category, limit=150)
    if not memories:
        return []

    q_toks = _tokens(query)
    scored: list[tuple[float, dict[str, Any]]] = []
    for mem in memories:
        m_toks = _tokens(mem["content"])
        overlap = len(q_toks & m_toks) if q_toks else 0
        # Always include high-importance core preferences (importance >= 4) even if query has no keyword match
        if q_toks and overlap == 0 and mem["importance"] < 4:
            continue
        score = overlap * 3.0 + mem["importance"] * 1.1 + min(mem["access_count"], 10) * 0.15
        scored.append((score, mem))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    selected = [m for _, m in scored[:limit]]
    storage.touch_memories([m["id"] for m in selected])
    return selected


def get_prompt_memory_block(query: str) -> str:
    """Build a compact context block of relevant user memories and active tasks."""
    recalled = recall(query=query, limit=6)
    pending_tasks = storage.list_tasks("pending")[:5]

    parts: list[str] = []
    if recalled:
        mem_lines = [f"- [{m['category']}] {m['content']}" for m in recalled]
        parts.append("Long-Term User Memory:\n" + "\n".join(mem_lines))
    if pending_tasks:
        task_lines = [f"- #{t['id']} ({t['priority']}): {t['title']}" for t in pending_tasks]
        parts.append("Active Pending Tasks:\n" + "\n".join(task_lines))
    return "\n\n".join(parts)
