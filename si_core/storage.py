"""Thread-safe SQLite persistence layer for SI memory, jobs, approvals, tasks, notes, and routines."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "si_data"
OUTPUTS_DIR = DATA_DIR / "outputs"
SCREENSHOTS_DIR = DATA_DIR / "screenshots"
DB_PATH = DATA_DIR / "si_memory.db"

_DB_LOCK = threading.Lock()

DEFAULT_ROUTINES = [
    {
        "name": "Morning Briefing",
        "description": "Compile date/time, weather, pending tasks, recent notes, memories, and system telemetry.",
        "prompt": (
            "Run my Morning Briefing: check current date and time, check local weather, "
            "review all pending tasks and notes, run system telemetry, and give me a crisp, "
            "prioritized action plan for the day."
        ),
    },
    {
        "name": "System Health Check",
        "description": "Inspect live CPU, memory, disk, battery, top processes, and workspace status.",
        "prompt": (
            "Run a full system performance check using get_system_telemetry and list_running_processes, "
            "and report any bottlenecks or optimization recommendations."
        ),
    },
    {
        "name": "Organize Downloads (Preview)",
        "description": "Scan the Downloads folder and preview safe category sorting without moving files yet.",
        "prompt": "Scan my Downloads folder in dry-run mode using organize_folder and summarize what can be organized.",
    },
    {
        "name": "End-of-Day Review",
        "description": "Summarize completed vs pending tasks and generate a formatted PDF daily report.",
        "prompt": (
            "Review all pending and completed tasks plus today's notes, summarize progress, "
            "and generate a clean PDF daily report using generate_pdf_report."
        ),
    },
]


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
    except sqlite3.DatabaseError:
        pass
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    """Create database tables and seed default routines & preferences if empty."""
    with _DB_LOCK:
        with _connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL DEFAULT 'default',
                    sender TEXT NOT NULL,
                    text TEXT NOT NULL,
                    model TEXT DEFAULT '',
                    actions_json TEXT DEFAULT '[]',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    priority TEXT NOT NULL DEFAULT 'normal',
                    category TEXT NOT NULL DEFAULT 'general',
                    due_at TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    completed_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    tags TEXT DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS routines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    prompt TEXT NOT NULL,
                    last_run_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS activity_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool_name TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ok',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    category TEXT NOT NULL DEFAULT 'fact',
                    key_norm TEXT NOT NULL,
                    content TEXT NOT NULL,
                    importance INTEGER NOT NULL DEFAULT 3,
                    access_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    prompt TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'queued',
                    route_tier TEXT DEFAULT '',
                    model_used TEXT DEFAULT '',
                    steps_json TEXT DEFAULT '[]',
                    tools_json TEXT DEFAULT '[]',
                    result_text TEXT DEFAULT '',
                    error_text TEXT DEFAULT '',
                    retry_count INTEGER NOT NULL DEFAULT 0,
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    finished_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS approvals (
                    id TEXT PRIMARY KEY,
                    job_id TEXT DEFAULT '',
                    tool_name TEXT NOT NULL,
                    args_json TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    risk_level TEXT NOT NULL DEFAULT 'high',
                    status TEXT NOT NULL DEFAULT 'pending',
                    result_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    decided_at TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS preferences (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS brain_skills (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern_key TEXT NOT NULL UNIQUE,
                    task_example TEXT NOT NULL,
                    solution_recipe TEXT NOT NULL,
                    tools_json TEXT DEFAULT '[]',
                    time_bucket TEXT NOT NULL DEFAULT 'all',
                    success_count INTEGER NOT NULL DEFAULT 1,
                    fail_count INTEGER NOT NULL DEFAULT 0,
                    confidence REAL NOT NULL DEFAULT 0.67,
                    created_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS brain_lessons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    error_sig TEXT NOT NULL UNIQUE,
                    failed_action TEXT NOT NULL,
                    fix_recipe TEXT NOT NULL,
                    hit_count INTEGER NOT NULL DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS provider_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT DEFAULT '',
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    intent TEXT DEFAULT '',
                    privacy_level TEXT DEFAULT 'normal',
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    ttft_ms INTEGER DEFAULT NULL,
                    input_tokens INTEGER DEFAULT NULL,
                    output_tokens INTEGER DEFAULT NULL,
                    estimated_cost_usd REAL DEFAULT NULL,
                    tool_calls_count INTEGER NOT NULL DEFAULT 0,
                    tool_names_json TEXT DEFAULT '[]',
                    success INTEGER NOT NULL DEFAULT 1,
                    fallback_from TEXT DEFAULT '',
                    error_text TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS task_plans (
                    plan_id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    intent TEXT DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'planned',
                    checkpoint_step_id TEXT DEFAULT '',
                    plan_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM routines").fetchone()[0]
            if count == 0:
                for r in DEFAULT_ROUTINES:
                    conn.execute(
                        "INSERT OR IGNORE INTO routines (name, description, prompt) VALUES (?, ?, ?)",
                        (r["name"], r["description"], r["prompt"]),
                    )
            defaults = {
                "pc_control_armed": "true",
                "full_approval": "false",
                "privacy_policy": "strict",
                "operation_mode": "automatic",
                "preferred_provider": "auto",
                "ollama_base_url": "http://127.0.0.1:11434/v1",
                "local_model": "auto",
                "cloud_model": "auto",
                "openai_compat_url": "",
                "openai_compat_model": "",
                "theme": "dark",
                "voice_id": "ava",
                "voice_speed": "0.94",
                "recognition_language": "auto",
                "response_language": "match_user",
                "voice_language": "auto",
                "stt_engine": "whisper",
            }
            for k, v in defaults.items():
                conn.execute("INSERT OR IGNORE INTO preferences (key, value) VALUES (?, ?)", (k, v))
            conn.commit()


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------

def get_preferences() -> dict[str, str]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute("SELECT key, value FROM preferences").fetchall()
    return {r["key"]: r["value"] for r in rows}


def set_preference(key: str, value: str) -> None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO preferences (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )
            conn.commit()


# ---------------------------------------------------------------------------
# Messages / Conversation History
# ---------------------------------------------------------------------------

def add_message(
    sender: str,
    text: str,
    model: str = "",
    actions: list[dict[str, Any]] | None = None,
    session_id: str = "default",
) -> dict[str, Any]:
    now = _now_iso()
    actions_json = json.dumps(actions or [])
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO messages (session_id, sender, text, model, actions_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, sender, text, model, actions_json, now),
            )
            conn.commit()
            row_id = cur.lastrowid
    return {
        "id": row_id,
        "session_id": session_id,
        "sender": sender,
        "text": text,
        "model": model,
        "actions": actions or [],
        "created_at": now,
    }


def get_messages(session_id: str = "default", limit: int = 60) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                """
                SELECT id, session_id, sender, text, model, actions_json, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (session_id, limit),
            ).fetchall()
    result = []
    for row in reversed(rows):
        try:
            actions = json.loads(row["actions_json"] or "[]")
        except json.JSONDecodeError:
            actions = []
        result.append(
            {
                "id": row["id"],
                "session_id": row["session_id"],
                "sender": row["sender"],
                "text": row["text"],
                "model": row["model"],
                "actions": actions,
                "created_at": row["created_at"],
            }
        )
    return result


def clear_messages(session_id: str = "default") -> None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute("DELETE FROM messages WHERE session_id = ?", (session_id,))
            conn.commit()


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------

def create_task(
    title: str,
    priority: str = "normal",
    category: str = "general",
    due_at: str = "",
) -> dict[str, Any]:
    clean_priority = priority.lower().strip()
    if clean_priority not in {"high", "normal", "low"}:
        clean_priority = "normal"
    now = _now_iso()
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tasks (title, priority, category, due_at, status, created_at)
                VALUES (?, ?, ?, ?, 'pending', ?)
                """,
                (title.strip(), clean_priority, category.strip() or "general", due_at.strip(), now),
            )
            conn.commit()
            task_id = cur.lastrowid
    return get_task(task_id)  # type: ignore[return-value]


def get_task(task_id: int) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    return dict(row) if row else None


def list_tasks(status: str = "all") -> list[dict[str, Any]]:
    clean_status = status.lower().strip()
    with _DB_LOCK:
        with _connect() as conn:
            if clean_status in {"pending", "done"}:
                rows = conn.execute(
                    """
                    SELECT * FROM tasks WHERE status = ?
                    ORDER BY
                        CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                        id DESC
                    """,
                    (clean_status,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM tasks
                    ORDER BY
                        CASE status WHEN 'pending' THEN 0 ELSE 1 END,
                        CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END,
                        id DESC
                    """
                ).fetchall()
    return [dict(r) for r in rows]


def update_task_status(task_id: int, status: str) -> dict[str, Any] | None:
    clean_status = "done" if status.lower().strip() in {"done", "completed", "complete"} else "pending"
    completed_at = _now_iso() if clean_status == "done" else ""
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                "UPDATE tasks SET status = ?, completed_at = ? WHERE id = ?",
                (clean_status, completed_at, task_id),
            )
            conn.commit()
    return get_task(task_id)


def complete_task_by_identifier(identifier: str | int) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = None
            ident_str = str(identifier).strip()
            if ident_str.isdigit():
                row = conn.execute("SELECT * FROM tasks WHERE id = ?", (int(ident_str),)).fetchone()
            if row is None and ident_str:
                row = conn.execute(
                    "SELECT * FROM tasks WHERE status = 'pending' AND LOWER(title) LIKE ? ORDER BY id DESC LIMIT 1",
                    (f"%{ident_str.lower()}%",),
                ).fetchone()
            if row is None:
                return None
            completed_at = _now_iso()
            conn.execute(
                "UPDATE tasks SET status = 'done', completed_at = ? WHERE id = ?",
                (completed_at, row["id"]),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM tasks WHERE id = ?", (row["id"],)).fetchone()
            return dict(updated) if updated else None


def delete_task(task_id: int) -> bool:
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
            return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------

def upsert_note(title: str, content: str, tags: str = "") -> dict[str, Any]:
    now = _now_iso()
    clean_title = title.strip()
    with _DB_LOCK:
        with _connect() as conn:
            existing = conn.execute(
                "SELECT id FROM notes WHERE LOWER(title) = ?",
                (clean_title.lower(),),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE notes SET content = ?, tags = ?, updated_at = ? WHERE id = ?",
                    (content, tags.strip(), now, existing["id"]),
                )
                note_id = existing["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO notes (title, content, tags, updated_at) VALUES (?, ?, ?, ?)",
                    (clean_title, content, tags.strip(), now),
                )
                note_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
    return dict(row)  # type: ignore[arg-type]


def search_notes(query: str = "") -> list[dict[str, Any]]:
    q = query.strip().lower()
    with _DB_LOCK:
        with _connect() as conn:
            if q:
                rows = conn.execute(
                    """
                    SELECT * FROM notes
                    WHERE LOWER(title) LIKE ? OR LOWER(content) LIKE ? OR LOWER(tags) LIKE ?
                    ORDER BY updated_at DESC
                    """,
                    (f"%{q}%", f"%{q}%", f"%{q}%"),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM notes ORDER BY updated_at DESC").fetchall()
    return [dict(r) for r in rows]


def delete_note(note_id: int) -> bool:
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            conn.commit()
            return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Routines / Automations
# ---------------------------------------------------------------------------

def list_routines() -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute("SELECT * FROM routines ORDER BY id ASC").fetchall()
    return [dict(r) for r in rows]


def get_routine(identifier: str | int) -> dict[str, Any] | None:
    ident_str = str(identifier).strip()
    with _DB_LOCK:
        with _connect() as conn:
            row = None
            if ident_str.isdigit():
                row = conn.execute("SELECT * FROM routines WHERE id = ?", (int(ident_str),)).fetchone()
            if row is None and ident_str:
                row = conn.execute(
                    "SELECT * FROM routines WHERE LOWER(name) LIKE ? LIMIT 1",
                    (f"%{ident_str.lower()}%",),
                ).fetchone()
    return dict(row) if row else None


def upsert_routine(name: str, description: str, prompt: str) -> dict[str, Any]:
    clean_name = name.strip()
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO routines (name, description, prompt)
                VALUES (?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    description = excluded.description,
                    prompt = excluded.prompt
                """,
                (clean_name, description.strip(), prompt.strip()),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM routines WHERE name = ?", (clean_name,)).fetchone()
    return dict(row)  # type: ignore[arg-type]


def mark_routine_run(routine_id: int) -> None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                "UPDATE routines SET last_run_at = ? WHERE id = ?",
                (_now_iso(), routine_id),
            )
            conn.commit()


def delete_routine(routine_id: int) -> bool:
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute("DELETE FROM routines WHERE id = ?", (routine_id,))
            conn.commit()
            return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Long-Term Memories
# ---------------------------------------------------------------------------

def list_memories(category: str = "", limit: int = 100) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            if category.strip():
                rows = conn.execute(
                    "SELECT * FROM memories WHERE category = ? ORDER BY importance DESC, last_used_at DESC LIMIT ?",
                    (category.strip().lower(), limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM memories ORDER BY importance DESC, last_used_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
    return [dict(r) for r in rows]


def insert_or_update_memory(
    category: str,
    key_norm: str,
    content: str,
    importance: int = 3,
    existing_id: int | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    imp = max(1, min(5, int(importance)))
    cat = (category or "fact").strip().lower()
    with _DB_LOCK:
        with _connect() as conn:
            if existing_id is not None:
                conn.execute(
                    """
                    UPDATE memories
                    SET category = ?, key_norm = ?, content = ?, importance = ?, last_used_at = ?
                    WHERE id = ?
                    """,
                    (cat, key_norm, content.strip(), imp, now, existing_id),
                )
                mem_id = existing_id
            else:
                cur = conn.execute(
                    """
                    INSERT INTO memories (category, key_norm, content, importance, access_count, created_at, last_used_at)
                    VALUES (?, ?, ?, ?, 0, ?, ?)
                    """,
                    (cat, key_norm, content.strip(), imp, now, now),
                )
                mem_id = cur.lastrowid
            conn.commit()
            row = conn.execute("SELECT * FROM memories WHERE id = ?", (mem_id,)).fetchone()
    return dict(row)  # type: ignore[arg-type]


def touch_memories(memory_ids: list[int]) -> None:
    if not memory_ids:
        return
    now = _now_iso()
    with _DB_LOCK:
        with _connect() as conn:
            for mid in memory_ids:
                conn.execute(
                    "UPDATE memories SET access_count = access_count + 1, last_used_at = ? WHERE id = ?",
                    (now, mid),
                )
            conn.commit()


def delete_memory(memory_id: int) -> bool:
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            conn.commit()
            return cur.rowcount > 0


# ---------------------------------------------------------------------------
# Background & Execution Jobs
# ---------------------------------------------------------------------------

def create_job(title: str, prompt: str, route_tier: str = "") -> dict[str, Any]:
    job_id = uuid.uuid4().hex[:10]
    now = _now_iso()
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (id, title, prompt, status, route_tier, created_at)
                VALUES (?, ?, ?, 'queued', ?, ?)
                """,
                (job_id, title[:120], prompt, route_tier, now),
            )
            conn.commit()
    return get_job(job_id)  # type: ignore[return-value]


def update_job(job_id: str, **fields: Any) -> dict[str, Any] | None:
    allowed = {
        "status",
        "route_tier",
        "model_used",
        "steps_json",
        "tools_json",
        "result_text",
        "error_text",
        "retry_count",
        "duration_ms",
        "finished_at",
    }
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return get_job(job_id)
    set_clause = ", ".join(f"{k} = ?" for k in updates)
    vals = list(updates.values()) + [job_id]
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(f"UPDATE jobs SET {set_clause} WHERE id = ?", vals)
            conn.commit()
    return get_job(job_id)


def _deserialize_job(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["steps"] = json.loads(d.pop("steps_json", "[]") or "[]")
    except json.JSONDecodeError:
        d["steps"] = []
    try:
        d["tools"] = json.loads(d.pop("tools_json", "[]") or "[]")
    except json.JSONDecodeError:
        d["tools"] = []
    return d


def get_job(job_id: str) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    return _deserialize_job(row) if row else None


def list_jobs(limit: int = 30) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_deserialize_job(r) for r in rows]


def reconcile_interrupted_jobs() -> int:
    """Mark leftover queued/running jobs & task plans as interrupted after an unexpected server restart."""
    with _DB_LOCK:
        with _connect() as conn:
            now = _now_iso()
            cur = conn.execute(
                "UPDATE jobs SET status = 'interrupted', error_text = 'Interrupted by server restart', finished_at = ? "
                "WHERE status IN ('queued', 'running')",
                (now,),
            )
            conn.execute(
                "UPDATE task_plans SET status = 'interrupted', updated_at = ? WHERE status IN ('planned', 'running')",
                (now,),
            )
            conn.commit()
            return int(cur.rowcount or 0)


# ---------------------------------------------------------------------------
# Approvals Queue (Security Gate for Destructive/Sensitive Actions)
# ---------------------------------------------------------------------------

def create_approval(
    tool_name: str,
    args: dict[str, Any],
    reason: str,
    risk_level: str = "high",
    job_id: str = "",
) -> dict[str, Any]:
    app_id = uuid.uuid4().hex[:10]
    now = _now_iso()
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                """
                INSERT INTO approvals (id, job_id, tool_name, args_json, reason, risk_level, status, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (app_id, job_id, tool_name, json.dumps(args), reason, risk_level, now),
            )
            conn.commit()
    return get_approval(app_id)  # type: ignore[return-value]


def _deserialize_approval(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["args"] = json.loads(d.pop("args_json", "{}") or "{}")
    except json.JSONDecodeError:
        d["args"] = {}
    try:
        d["result"] = json.loads(d.pop("result_json", "{}") or "{}")
    except json.JSONDecodeError:
        d["result"] = {}
    return d


def get_approval(approval_id: str) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute("SELECT * FROM approvals WHERE id = ?", (approval_id,)).fetchone()
    return _deserialize_approval(row) if row else None


def list_approvals(status: str = "pending") -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            if status == "all":
                rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC LIMIT 40").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC",
                    (status,),
                ).fetchall()
    return [_deserialize_approval(r) for r in rows]


def update_approval(approval_id: str, status: str, result: dict[str, Any] | None = None) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                "UPDATE approvals SET status = ?, result_json = ?, decided_at = ? WHERE id = ?",
                (status, json.dumps(result or {}), _now_iso(), approval_id),
            )
            conn.commit()
    return get_approval(approval_id)


# ---------------------------------------------------------------------------
# Activity Log
# ---------------------------------------------------------------------------

def log_activity(tool_name: str, summary: str, status: str = "ok") -> None:
    with _DB_LOCK:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO activity_log (tool_name, summary, status, created_at) VALUES (?, ?, ?, ?)",
                (tool_name, summary[:500], status, _now_iso()),
            )
            conn.commit()


def get_activity_log(limit: int = 40) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM activity_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Adaptive Brain Skills & Error Lessons
# ---------------------------------------------------------------------------

def _deserialize_brain_skill(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    try:
        d["tools"] = json.loads(d.pop("tools_json", "[]") or "[]")
    except json.JSONDecodeError:
        d["tools"] = []
    return d


def upsert_brain_skill(
    pattern_key: str,
    task_example: str,
    solution_recipe: str,
    tools_used: list[str] | None = None,
    time_bucket: str = "all",
    succeeded: bool = True,
) -> dict[str, Any]:
    now = _now_iso()
    tools_json = json.dumps(tools_used or [])
    with _DB_LOCK:
        with _connect() as conn:
            existing = conn.execute("SELECT * FROM brain_skills WHERE pattern_key = ?", (pattern_key,)).fetchone()
            if existing:
                succ = int(existing["success_count"]) + (1 if succeeded else 0)
                fail = int(existing["fail_count"]) + (0 if succeeded else 1)
                conf = round((succ + 1.0) / (succ + fail + 2.0), 3)
                new_recipe = solution_recipe if (succeeded and solution_recipe) else existing["solution_recipe"]
                new_tools = tools_json if (succeeded and tools_used) else existing["tools_json"]
                new_bucket = time_bucket if time_bucket != "all" else existing["time_bucket"]
                conn.execute(
                    "UPDATE brain_skills SET task_example = ?, solution_recipe = ?, tools_json = ?, time_bucket = ?, "
                    "success_count = ?, fail_count = ?, confidence = ?, last_used_at = ? WHERE id = ?",
                    (task_example[:180], new_recipe[:500], new_tools, new_bucket, succ, fail, conf, now, existing["id"]),
                )
                row_id = existing["id"]
            else:
                succ = 1 if succeeded else 0
                fail = 0 if succeeded else 1
                conf = round((succ + 1.0) / (succ + fail + 2.0), 3)
                cur = conn.execute(
                    "INSERT INTO brain_skills (pattern_key, task_example, solution_recipe, tools_json, time_bucket, "
                    "success_count, fail_count, confidence, created_at, last_used_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (pattern_key, task_example[:180], solution_recipe[:500], tools_json, time_bucket, succ, fail, conf, now, now),
                )
                row_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute("SELECT * FROM brain_skills WHERE id = ?", (row_id,)).fetchone()
    assert row is not None
    return _deserialize_brain_skill(row)


def list_brain_skills(limit: int = 80) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM brain_skills ORDER BY confidence DESC, success_count DESC, last_used_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_deserialize_brain_skill(r) for r in rows]


def delete_brain_skill(skill_id: int) -> bool:
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute("DELETE FROM brain_skills WHERE id = ?", (skill_id,))
            conn.commit()
            return cur.rowcount > 0


def upsert_brain_lesson(error_sig: str, failed_action: str, fix_recipe: str) -> dict[str, Any]:
    now = _now_iso()
    with _DB_LOCK:
        with _connect() as conn:
            existing = conn.execute("SELECT * FROM brain_lessons WHERE error_sig = ?", (error_sig,)).fetchone()
            if existing:
                hits = int(existing["hit_count"]) + 1
                conn.execute(
                    "UPDATE brain_lessons SET failed_action = ?, fix_recipe = ?, hit_count = ?, updated_at = ? WHERE id = ?",
                    (failed_action[:220], fix_recipe[:400], hits, now, existing["id"]),
                )
                row_id = existing["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO brain_lessons (error_sig, failed_action, fix_recipe, hit_count, updated_at) VALUES (?, ?, ?, 1, ?)",
                    (error_sig[:180], failed_action[:220], fix_recipe[:400], now),
                )
                row_id = int(cur.lastrowid)
            conn.commit()
            row = conn.execute("SELECT * FROM brain_lessons WHERE id = ?", (row_id,)).fetchone()
    assert row is not None
    return dict(row)


def list_brain_lessons(limit: int = 40) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM brain_lessons ORDER BY hit_count DESC, updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def get_brain_stats() -> dict[str, Any]:
    with _DB_LOCK:
        with _connect() as conn:
            s_row = conn.execute(
                "SELECT COUNT(*) AS cnt, COALESCE(SUM(success_count), 0) AS ok_cnt, "
                "COALESCE(SUM(fail_count), 0) AS err_cnt, COALESCE(AVG(confidence), 0.0) AS avg_conf FROM brain_skills"
            ).fetchone()
            l_row = conn.execute("SELECT COUNT(*) AS cnt FROM brain_lessons").fetchone()
    ok_cnt = int(s_row["ok_cnt"] or 0)
    err_cnt = int(s_row["err_cnt"] or 0)
    total = ok_cnt + err_cnt
    return {
        "skills_count": int(s_row["cnt"] or 0),
        "lessons_count": int(l_row["cnt"] or 0),
        "episodes_trained": total,
        "success_rate": round((ok_cnt / total) * 100, 1) if total > 0 else 100.0,
        "avg_confidence": round(float(s_row["avg_conf"] or 0.0) * 100, 1),
    }


# ---------------------------------------------------------------------------
# Provider Intelligence Telemetry
# ---------------------------------------------------------------------------

def insert_provider_telemetry(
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
    estimated_cost_usd: float | None = None,
    tool_calls_count: int = 0,
    tool_names: list[str] | None = None,
    success: bool = True,
    fallback_from: str = "",
    error_text: str = "",
) -> dict[str, Any]:
    now = _now_iso()
    tools_json = json.dumps(tool_names or [])
    with _DB_LOCK:
        with _connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO provider_telemetry (
                    job_id, provider, model, intent, privacy_level, latency_ms, ttft_ms,
                    input_tokens, output_tokens, estimated_cost_usd, tool_calls_count,
                    tool_names_json, success, fallback_from, error_text, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    provider,
                    model,
                    intent,
                    privacy_level,
                    int(latency_ms),
                    ttft_ms,
                    input_tokens,
                    output_tokens,
                    estimated_cost_usd,
                    int(tool_calls_count),
                    tools_json,
                    1 if success else 0,
                    fallback_from,
                    (error_text or "")[:300],
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM provider_telemetry WHERE id = ?", (cur.lastrowid,)).fetchone()
    d = dict(row) if row else {}
    if d:
        try:
            d["tool_names"] = json.loads(d.pop("tool_names_json", "[]") or "[]")
        except json.JSONDecodeError:
            d["tool_names"] = []
        d["success"] = bool(d.get("success", 1))
    return d


def list_provider_telemetry(limit: int = 50) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM provider_telemetry ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["tool_names"] = json.loads(d.pop("tool_names_json", "[]") or "[]")
        except json.JSONDecodeError:
            d["tool_names"] = []
        d["success"] = bool(d.get("success", 1))
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Structured Plan Checkpoints
# ---------------------------------------------------------------------------

def save_plan_checkpoint(
    *,
    plan_id: str,
    job_id: str,
    goal: str,
    intent: str,
    status: str,
    checkpoint_step_id: str,
    plan_dict: dict[str, Any],
) -> dict[str, Any]:
    now = _now_iso()
    raw_json = json.dumps(plan_dict, default=str)
    with _DB_LOCK:
        with _connect() as conn:
            existing = conn.execute("SELECT plan_id FROM task_plans WHERE plan_id = ?", (plan_id,)).fetchone()
            if existing:
                conn.execute(
                    "UPDATE task_plans SET status = ?, checkpoint_step_id = ?, plan_json = ?, updated_at = ? WHERE plan_id = ?",
                    (status, checkpoint_step_id, raw_json, now, plan_id),
                )
            else:
                conn.execute(
                    "INSERT INTO task_plans (plan_id, job_id, goal, intent, status, checkpoint_step_id, plan_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (plan_id, job_id, goal[:240], intent, status, checkpoint_step_id, raw_json, now, now),
                )
            conn.commit()
    return plan_dict


def get_plan_by_id(plan_id: str) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute(
                "SELECT * FROM task_plans WHERE plan_id = ? LIMIT 1",
                (plan_id,),
            ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["plan"] = json.loads(d.pop("plan_json", "{}"))
    except json.JSONDecodeError:
        d["plan"] = {}
    return d


def get_plan_by_job(job_id: str) -> dict[str, Any] | None:
    with _DB_LOCK:
        with _connect() as conn:
            row = conn.execute(
                "SELECT * FROM task_plans WHERE job_id = ? ORDER BY updated_at DESC LIMIT 1",
                (job_id,),
            ).fetchone()
    if not row:
        return None
    d = dict(row)
    try:
        d["plan"] = json.loads(d.pop("plan_json", "{}"))
    except json.JSONDecodeError:
        d["plan"] = {}
    return d


def list_interrupted_plans(limit: int = 10) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM task_plans WHERE status IN ('interrupted', 'paused') ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["plan"] = json.loads(d.pop("plan_json", "{}"))
        except json.JSONDecodeError:
            d["plan"] = {}
        out.append(d)
    return out


def list_plans(limit: int = 25) -> list[dict[str, Any]]:
    with _DB_LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT * FROM task_plans ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        try:
            d["plan"] = json.loads(d.pop("plan_json", "{}"))
        except json.JSONDecodeError:
            d["plan"] = {}
        out.append(d)
    return out
