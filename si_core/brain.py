"""Adaptive Self-Training Brain: learns winning task recipes, error fixes, and time-of-day habits."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from si_core import memory, storage

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "to", "of", "in", "on", "for",
    "with", "and", "or", "my", "i", "me", "please", "pls", "can", "you", "karo",
    "kar", "do", "karna", "mera", "meri", "mere", "abhi", "jaldi", "hai", "si",
    "this", "that", "it", "from", "into", "now", "all",
}


def get_time_bucket(dt: datetime | None = None) -> str:
    hr = (dt or datetime.now()).hour
    if 5 <= hr <= 11:
        return "morning"
    if 12 <= hr <= 16:
        return "afternoon"
    if 17 <= hr <= 21:
        return "evening"
    return "night"


def _keywords(text: str) -> list[str]:
    clean = re.sub(r"[^a-z0-9_+.\-\s]", " ", (text or "").lower())
    seen: list[str] = []
    for tok in clean.split():
        if len(tok) > 1 and tok not in _STOPWORDS and tok not in seen:
            seen.append(tok)
    return seen


def _pattern_key(prompt: str, intent: str = "") -> str:
    toks = sorted(_keywords(prompt)[:6])
    prefix = (intent or "task").strip().lower()
    if not toks:
        return f"{prefix}::general"
    return f"{prefix}::" + " ".join(toks)


def _format_step(action: dict[str, Any]) -> str:
    tool = action.get("tool", "")
    args = action.get("args") or {}
    if not args:
        return f"{tool}()"
    interesting = []
    for k in ("command", "package_id_or_name", "app_name", "process_name", "path", "folder_path", "url", "action", "value", "query"):
        if k in args and args[k] not in ("", None):
            val = str(args[k]).replace("\n", " ")[:75]
            interesting.append(f"{k}={val!r}")
    if not interesting:
        for k, v in list(args.items())[:2]:
            interesting.append(f"{k}={str(v)[:50]!r}")
    return f"{tool}({', '.join(interesting)})"


def learn_from_episode(
    prompt: str,
    intent: str,
    actions: list[dict[str, Any]],
    final_text: str = "",
    succeeded: bool = True,
    error_text: str = "",
) -> dict[str, Any] | None:
    """Distill a completed or failed execution into persistent skills and error-avoidance lessons."""
    clean = (prompt or "").strip()
    if not clean or len(clean) < 4:
        return None
    # Pure conversational chat without tools doesn't need skill storage unless explicitly taught
    if not actions and succeeded and intent == "simple":
        return None

    bucket = get_time_bucket()
    p_key = _pattern_key(clean, intent)
    ok_actions = [a for a in actions if a.get("ok", True)]
    bad_actions = [a for a in actions if not a.get("ok", True)]

    learned_skill = None
    if ok_actions:
        steps_str = " -> ".join(_format_step(a) for a in ok_actions[:4])
        tools_used = [a.get("tool", "") for a in ok_actions if a.get("tool")]
        learned_skill = storage.upsert_brain_skill(
            pattern_key=p_key,
            task_example=clean,
            solution_recipe=steps_str,
            tools_used=tools_used,
            time_bucket=bucket,
            succeeded=True,
        )
    elif not succeeded or bad_actions:
        err_msg = error_text or (bad_actions[-1].get("summary", "") if bad_actions else "Failed")
        recipe = f"Avoid direct retry without fixing: {err_msg[:180]}"
        tools_used = [a.get("tool", "") for a in actions if a.get("tool")]
        learned_skill = storage.upsert_brain_skill(
            pattern_key=p_key,
            task_example=clean,
            solution_recipe=recipe,
            tools_used=tools_used,
            time_bucket=bucket,
            succeeded=False,
        )

    # Error -> Fix pairing: when an early step failed and a later step succeeded
    if bad_actions and ok_actions:
        fix_str = " -> ".join(_format_step(a) for a in ok_actions[-2:])
        for ba in bad_actions:
            summary = str(ba.get("summary") or "failed")
            sig_toks = _keywords(f"{ba.get('tool', '')} {summary}")[:5]
            sig = " ".join(sig_toks) or str(ba.get("tool", "error"))
            storage.upsert_brain_lesson(
                error_sig=sig,
                failed_action=f"{_format_step(ba)} => {summary[:100]}",
                fix_recipe=fix_str,
            )

    return learned_skill


def teach_skill(task_pattern: str, solution_recipe: str, time_bucket: str = "all") -> dict[str, Any]:
    """Explicitly teach SI how to complete a task and reinforce long-term memory."""
    clean_task = task_pattern.strip()
    clean_sol = solution_recipe.strip()
    if not clean_task or not clean_sol:
        return {"ok": False, "error": "Both task_pattern and solution_recipe are required."}
    p_key = _pattern_key(clean_task, "taught")
    skill = storage.upsert_brain_skill(
        pattern_key=p_key,
        task_example=clean_task,
        solution_recipe=clean_sol,
        tools_used=[],
        time_bucket=time_bucket or get_time_bucket(),
        succeeded=True,
    )
    memory.remember(f"Workflow for '{clean_task}': {clean_sol}", category="workflow", importance=4)
    return {"ok": True, "skill": skill}


def find_fix_for_error(error_text: str) -> str:
    """Return a previously learned fix recipe if stderr/error matches a known lesson."""
    err_toks = set(_keywords(error_text))
    if not err_toks:
        return ""
    lessons = storage.list_brain_lessons(limit=40)
    best_score = 0
    best_fix = ""
    for les in lessons:
        l_toks = set(_keywords(f"{les['error_sig']} {les['failed_action']}"))
        overlap = len(err_toks & l_toks)
        if overlap > best_score and overlap >= 2:
            best_score = overlap
            best_fix = les["fix_recipe"]
    return best_fix


def retrieve_brain_context(prompt: str, intent: str = "") -> str:
    """Build compact learned-skill & error-avoidance prompt injection adapted to task & time."""
    q_toks = set(_keywords(prompt))
    bucket = get_time_bucket()
    skills = storage.list_brain_skills(limit=80)
    lessons = storage.list_brain_lessons(limit=30)

    matched_skills: list[tuple[float, dict[str, Any]]] = []
    for sk in skills:
        s_toks = set(_keywords(f"{sk['task_example']} {sk['pattern_key']}"))
        overlap = len(q_toks & s_toks)
        if overlap == 0:
            continue
        time_bonus = 0.5 if sk.get("time_bucket") == bucket else 0.0
        score = overlap * 2.5 + float(sk.get("confidence", 0.5)) * 2.0 + time_bonus
        matched_skills.append((score, sk))

    matched_skills.sort(key=lambda x: x[0], reverse=True)
    top_skills = [sk for _, sk in matched_skills[:3]]

    matched_lessons: list[dict[str, Any]] = []
    for les in lessons:
        l_toks = set(_keywords(f"{les['error_sig']} {les['failed_action']}"))
        if len(q_toks & l_toks) >= 1:
            matched_lessons.append(les)
        if len(matched_lessons) >= 2:
            break

    lines: list[str] = [f"Adaptive Brain (Time: {bucket}):"]
    if top_skills:
        for sk in top_skills:
            pct = int(round(float(sk.get("confidence", 0.7)) * 100))
            lines.append(f"- [Learned Skill {pct}% | {sk['time_bucket']}] '{sk['task_example'][:70]}' -> {sk['solution_recipe']}")
    if matched_lessons:
        for les in matched_lessons:
            lines.append(f"- [Error Fix] If `{les['failed_action'][:80]}` fails -> {les['fix_recipe']}")

    if len(lines) == 1:
        # Still provide time awareness cleanly when no prior skill matched
        return f"Adaptive Context: Local time is {datetime.now().strftime('%I:%M %p')} ({bucket})."
    return "\n".join(lines)


def consolidate_and_train() -> dict[str, Any]:
    """Mine historical jobs & activity logs to train/strengthen skills and prune weak duplicates."""
    jobs = storage.list_jobs(limit=80)
    mined = 0
    for j in jobs:
        if j.get("status") != "completed":
            continue
        tools_list = j.get("tools") or []
        if not tools_list:
            continue
        p_key = _pattern_key(j.get("prompt", ""), j.get("route_tier", ""))
        steps_hint = " -> ".join(f"{t}(...)" for t in tools_list[:4])
        # Determine historical time bucket from created_at if valid
        bucket = "all"
        created = str(j.get("created_at") or "")
        if "T" in created:
            try:
                hr = int(created.split("T")[1].split(":")[0])
                bucket = "morning" if 5 <= hr <= 11 else "afternoon" if 12 <= hr <= 16 else "evening" if 17 <= hr <= 21 else "night"
            except Exception:
                bucket = "all"
        existing = [s for s in storage.list_brain_skills(limit=80) if s["pattern_key"] == p_key]
        if not existing:
            storage.upsert_brain_skill(
                pattern_key=p_key,
                task_example=j.get("prompt") or j.get("title") or p_key,
                solution_recipe=steps_hint,
                tools_used=tools_list,
                time_bucket=bucket,
                succeeded=True,
            )
            mined += 1

    # Seed foundational error-avoidance lessons if DB has none yet
    if not storage.list_brain_lessons(limit=1):
        storage.upsert_brain_lesson(
            error_sig="powershell valid statement separator",
            failed_action="powershell command using '&&'",
            fix_recipe="Use ';' or split commands, or pass shell='cmd' in run_terminal_command",
        )
        storage.upsert_brain_lesson(
            error_sig="unknown tool launch_app install winget",
            failed_action="calling non-existent tool name",
            fix_recipe="Use launch_app, install_app_winget, or run_terminal_command from declared tools only",
        )

    stats = storage.get_brain_stats()
    stats["newly_mined"] = mined
    stats["time_bucket"] = get_time_bucket()
    return {"ok": True, **stats}


def get_brain_overview() -> dict[str, Any]:
    stats = storage.get_brain_stats()
    stats["time_bucket"] = get_time_bucket()
    return {
        "stats": stats,
        "skills": storage.list_brain_skills(limit=40),
        "lessons": storage.list_brain_lessons(limit=25),
    }
