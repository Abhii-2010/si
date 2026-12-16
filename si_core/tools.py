"""Unified tool registry for SI Autonomous Personal Computer Operator."""

from __future__ import annotations

import ast
import math
import operator
import platform
import statistics
from datetime import datetime
from typing import Any

import psutil

from si_core import laptop_control, memory, storage, tools_desktop, tools_files_dev, tools_web

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}

_SAFE_MATH_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "sum": sum,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "exp": math.exp,
    "ceil": math.ceil,
    "floor": math.floor,
    "mean": statistics.mean,
    "median": statistics.median,
}

_SAFE_MATH_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _eval_math_node(node: ast.AST) -> Any:
    if isinstance(node, ast.Expression):
        return _eval_math_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.Name) and node.id in _SAFE_MATH_CONSTS:
        return _SAFE_MATH_CONSTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
        left = _eval_math_node(node.left)
        right = _eval_math_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise ValueError("Exponent too large")
        return _BINARY_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_math_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_MATH_FUNCS:
        return _SAFE_MATH_FUNCS[node.func.id](*[_eval_math_node(a) for a in node.args])
    if isinstance(node, (ast.List, ast.Tuple)):
        return [_eval_math_node(elt) for elt in node.elts]
    raise ValueError(f"Unsupported expression node: {type(node).__name__}")


def get_current_datetime() -> dict[str, Any]:
    """Get the current local date, time, day of the week, and timezone."""
    now = datetime.now().astimezone()
    return {
        "iso": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%I:%M %p"),
        "day_of_week": now.strftime("%A"),
        "timezone": str(now.tzinfo or "Local"),
    }


def get_system_telemetry() -> dict[str, Any]:
    """Read real-time computer telemetry: CPU usage, RAM, disk space, battery, and system uptime."""
    cpu_percent = psutil.cpu_percent(interval=0.15)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(str(storage.BASE_DIR.anchor or "/"))
    boot_dt = datetime.fromtimestamp(psutil.boot_time())
    uptime_secs = int((datetime.now() - boot_dt).total_seconds())
    hours, rem = divmod(uptime_secs, 3600)
    mins, _ = divmod(rem, 60)

    battery_info: dict[str, Any] | None = None
    try:
        batt = psutil.sensors_battery()
        if batt is not None:
            battery_info = {"percent": round(batt.percent, 1), "plugged_in": bool(batt.power_plugged)}
    except Exception:
        battery_info = None

    return {
        "status": "OPTIMAL" if cpu_percent < 85 and mem.percent < 90 else "ELEVATED_LOAD",
        "os": f"{platform.system()} {platform.release()}",
        "machine": platform.node(),
        "cpu_percent": round(cpu_percent, 1),
        "cpu_cores": psutil.cpu_count(logical=True),
        "memory_percent": round(mem.percent, 1),
        "memory_used_gb": round(mem.used / (1024**3), 2),
        "memory_total_gb": round(mem.total / (1024**3), 2),
        "disk_percent": round(disk.percent, 1),
        "disk_free_gb": round(disk.free / (1024**3), 2),
        "disk_total_gb": round(disk.total / (1024**3), 2),
        "uptime": f"{hours}h {mins}m",
        "battery": battery_info,
    }


def add_task(title: str, priority: str = "normal", due_at: str = "", category: str = "general") -> dict[str, Any]:
    """Create a persistent task or reminder in SI's task manager."""
    if not title or not title.strip():
        return {"ok": False, "error": "Task title cannot be empty."}
    return {"ok": True, "task": storage.create_task(title=title, priority=priority, category=category, due_at=due_at)}


def list_tasks(status: str = "pending") -> dict[str, Any]:
    """List tasks filtered by 'pending', 'done', or 'all'."""
    tasks = storage.list_tasks(status=status)
    return {"ok": True, "count": len(tasks), "status_filter": status, "tasks": tasks}


def complete_task(task_id_or_title: str) -> dict[str, Any]:
    """Mark a task completed using its numeric ID or partial title."""
    updated = storage.complete_task_by_identifier(task_id_or_title)
    if not updated:
        return {"ok": False, "error": f"No matching task found for '{task_id_or_title}'."}
    return {"ok": True, "task": updated}


def delete_task(task_id: int) -> dict[str, Any]:
    """Delete a task permanently by numeric ID."""
    return {"ok": storage.delete_task(int(task_id)), "task_id": int(task_id)}


def save_note(title: str, content: str, tags: str = "") -> dict[str, Any]:
    """Save or update a persistent note/memo."""
    if not title.strip() or not content.strip():
        return {"ok": False, "error": "Note title and content are required."}
    return {"ok": True, "note": storage.upsert_note(title=title, content=content, tags=tags)}


def search_notes(query: str = "") -> dict[str, Any]:
    """Search saved notes by keyword, or pass empty string to list all."""
    notes = storage.search_notes(query=query)
    return {"ok": True, "count": len(notes), "notes": notes}


def remember_fact(content: str, category: str = "preference", importance: int = 4) -> dict[str, Any]:
    """Save a long-term memory about the user's preferences, projects, folders, workflows, or recurring solutions.

    Args:
        content: Clear factual memory to store long-term.
        category: One of 'preference', 'project', 'workflow', 'environment', 'fact', 'error_fix'.
        importance: 1 (low) to 5 (critical).
    """
    return memory.remember(content=content, category=category, importance=importance)


def recall_memories(query: str = "", category: str = "") -> dict[str, Any]:
    """Retrieve stored long-term memories matching query or category."""
    items = memory.recall(query=query, category=category, limit=12)
    return {"ok": True, "count": len(items), "memories": items}


def forget_memory(memory_id: int) -> dict[str, Any]:
    """Delete a stored long-term memory by ID."""
    return {"ok": storage.delete_memory(int(memory_id)), "memory_id": int(memory_id)}


def generate_daily_briefing() -> dict[str, Any]:
    """Compile a full daily executive snapshot: datetime, telemetry, pending tasks, notes, memories, and routines."""
    return {
        "ok": True,
        "datetime": get_current_datetime(),
        "telemetry": get_system_telemetry(),
        "pending_tasks": storage.list_tasks("pending"),
        "completed_tasks_count": len(storage.list_tasks("done")),
        "recent_notes": storage.search_notes("")[:5],
        "key_memories": memory.recall("", limit=6),
        "available_routines": [r["name"] for r in storage.list_routines()],
    }


def calculate_or_solve(expression: str) -> dict[str, Any]:
    """Safely evaluate a mathematical expression (+, -, *, /, **, sqrt, sin, cos, log, mean, median)."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
        return {"ok": True, "expression": expression, "result": _eval_math_node(tree)}
    except Exception as exc:
        return {"ok": False, "expression": expression, "error": str(exc)}


def create_routine(name: str, description: str, prompt: str) -> dict[str, Any]:
    """Create or update a reusable 1-click automation routine."""
    if not name.strip() or not prompt.strip():
        return {"ok": False, "error": "Routine name and prompt are required."}
    return {"ok": True, "routine": storage.upsert_routine(name=name, description=description, prompt=prompt)}


def switch_model(model_name: str) -> dict[str, Any]:
    """Switch SI's active AI model (e.g., 'auto', 'gemini-3.5-flash-lite', 'gemini-3.5-flash', 'ollama:qwen3:4b', 'local')."""
    from si_core import router
    return router.switch_active_model(model_name)


def teach_si(task_pattern: str, solution_recipe: str) -> dict[str, Any]:
    """Teach SI's adaptive brain how to complete a task reliably in the future."""
    from si_core import brain
    return brain.teach_skill(task_pattern=task_pattern, solution_recipe=solution_recipe)


def train_brain() -> dict[str, Any]:
    """Train and consolidate SI's adaptive brain from past task history, errors, and time patterns."""
    from si_core import brain
    return brain.consolidate_and_train()


ALL_TOOLS = [
    # Core & Productivity
    get_current_datetime,
    get_system_telemetry,
    add_task,
    list_tasks,
    complete_task,
    delete_task,
    save_note,
    search_notes,
    remember_fact,
    recall_memories,
    forget_memory,
    generate_daily_briefing,
    calculate_or_solve,
    create_routine,
    switch_model,
    teach_si,
    train_brain,
    # Desktop, Vision, Hardware & Apps
    laptop_control.laptop_control,
    laptop_control.run_laptop_mode,
    tools_desktop.capture_screen,
    tools_desktop.ocr_screen_read,
    tools_desktop.verify_screen_change,
    tools_desktop.mouse_action,
    tools_desktop.keyboard_action,
    tools_desktop.scroll_screen,
    tools_desktop.window_control,
    tools_desktop.uia_inspect,
    tools_desktop.uia_action,
    tools_desktop.clipboard_tool,
    tools_desktop.list_installed_apps,
    tools_desktop.launch_app,
    tools_desktop.close_app,
    tools_desktop.install_app_winget,
    tools_desktop.list_running_processes,
    # Filesystem, PDF, Terminal, Git & Docker
    tools_files_dev.fs_list,
    tools_files_dev.fs_search,
    tools_files_dev.fs_read,
    tools_files_dev.fs_write,
    tools_files_dev.fs_mkdir,
    tools_files_dev.fs_copy_or_move,
    tools_files_dev.fs_delete,
    tools_files_dev.organize_folder,
    tools_files_dev.generate_pdf_report,
    tools_files_dev.run_terminal_command,
    tools_files_dev.git_tool,
    tools_files_dev.docker_tool,
    # Web, Search, Weather & Playwright Browser Automation
    tools_web.web_search,
    tools_web.fetch_webpage,
    tools_web.get_weather,
    tools_web.open_web_url,
    tools_web.browser_automate,
]

TOOL_MAP: dict[str, Any] = {fn.__name__: fn for fn in ALL_TOOLS}
