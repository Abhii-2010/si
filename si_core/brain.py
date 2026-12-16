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


_MASTER_CURRICULUM: list[tuple[str, str, str, list[str], str]] = [
    ("coding::vscode install setup", "Install VS Code and verify launch", "install_app_winget(package_id_or_name='Microsoft.VisualStudioCode') -> run_terminal_command('code --version') -> launch_app('vscode')", ["install_app_winget", "run_terminal_command", "launch_app"], "all"),
    ("coding::cpp c++ compiler mingw g++", "Install and run C++ compiler dependencies", "run_terminal_command('winget install -e --id MSYS2.MSYS2 --accept-package-agreements --accept-source-agreements') -> run_terminal_command('C:\\\\msys64\\\\usr\\\\bin\\\\bash.exe -lc \"pacman -S --noconfirm mingw-w64-ucrt-x86_64-gcc\"') -> run_terminal_command('g++ --version')", ["run_terminal_command"], "all"),
    ("coding::cpp compile run debug", "Compile and execute a C++ program", "fs_read(path) -> run_terminal_command('g++ main.cpp -o main.exe && .\\\\main.exe') -> inspect stderr on error & fix via fs_write", ["fs_read", "run_terminal_command", "fs_write"], "all"),
    ("coding::python run script venv", "Run or debug Python scripts in workspace", "run_terminal_command('python script.py') -> on ImportError install via run_terminal_command('pip install <pkg>') and re-run", ["run_terminal_command", "fs_read", "fs_write"], "all"),
    ("coding::node npm vite frontend build", "Build or verify Node.js / React Vite project", "run_terminal_command('npm install && npm run build', cwd='frontend') -> inspect compiler/bundling errors & patch source", ["run_terminal_command", "fs_read", "fs_write"], "all"),
    ("coding::java compile run javac", "Compile and execute Java files", "fs_read(path) -> run_terminal_command('javac File.java && java File')", ["fs_read", "run_terminal_command"], "all"),
    ("coding::git status commit repo push", "Inspect Git repo status and commits cleanly", "git_tool(action='status') -> git_tool(action='diff') -> run_terminal_command('git status -s')", ["git_tool", "run_terminal_command"], "all"),
    ("coding::docker container logs ps", "Diagnose Docker containers and logs", "docker_tool(action='ps') -> docker_tool(action='logs', target='<container>')", ["docker_tool"], "all"),
    ("local_op::downloads desktop cleanup organize", "Organize messy Downloads or Desktop folders", "organize_folder(folder_path='Downloads', dry_run=False) -> report moved file count", ["organize_folder"], "all"),
    ("local_op::pdf find search report", "Find PDFs across folders and generate PDF report", "fs_search(root_dir='~', extension='.pdf') -> fs_read(path) -> generate_pdf_report(filename, title, body_markdown)", ["fs_search", "fs_read", "generate_pdf_report"], "all"),
    ("local_op::winget install app software", "Install Windows apps silently without prompts", "install_app_winget(package_id_or_name) -> if locked/timeout check list_running_processes & run_terminal_command('winget install -e --id <id> --silent --accept-package-agreements --accept-source-agreements')", ["install_app_winget", "list_running_processes", "run_terminal_command"], "all"),
    ("app_launch::open close app window", "Open or locate installed Windows applications", "launch_app(app_name_or_path) -> if ambiguous run list_installed_apps(filter_text) then launch_app(exact_name)", ["launch_app", "list_installed_apps"], "all"),
    ("local_op::laptop hardware volume brightness", "Control laptop volume, brightness, mute, or dark mode", "laptop_control(action, value) -> confirm exact percentage or state returned", ["laptop_control"], "all"),
    ("local_op::laptop focus night coding mode", "Switch laptop into Focus, Night, Coding, Clean, or Morning mode", "run_laptop_mode(mode_name) -> apply multi-setting optimization cleanly", ["run_laptop_mode"], "all"),
    ("local_op::system cpu ram performance processes", "Check PC health, CPU, RAM, GPU, and heavy apps", "get_system_telemetry() -> list_running_processes() -> offer cleanup or close_app if congested", ["get_system_telemetry", "list_running_processes"], "all"),
    ("vision::screen screenshot inspect ui click", "See what is on screen and interact with desktop UI", "capture_screen(question) -> window_control / mouse_action / keyboard_action / scroll_screen", ["capture_screen", "window_control", "mouse_action", "keyboard_action"], "all"),
    ("reasoning::web search research summarize", "Research topic online and synthesize verified summary", "web_search(query) -> fetch_webpage(url) on top sources -> cite verified facts only", ["web_search", "fetch_webpage"], "all"),
    ("local_op::browser chrome form website automate", "Open URLs or automate multi-step Chrome workflows", "open_web_url(url) or browser_automate(url, steps_json)", ["open_web_url", "browser_automate"], "all"),
    ("local_op::morning briefing daily schedule", "Morning startup check: tasks, system health, weather", "generate_daily_briefing() -> get_system_telemetry() -> get_weather()", ["generate_daily_briefing", "get_system_telemetry", "get_weather"], "morning"),
    ("local_op::night wind down eye care mode", "Nighttime comfort: dim brightness, Windows dark mode, focus", "run_laptop_mode('night') -> laptop_control('set_brightness', '25')", ["run_laptop_mode", "laptop_control"], "night"),
    ("local_op::memory preference workflow recall", "Remember and recall user preferences, stacks, and folders", "remember_fact(content, category, importance) -> recall_memories(query)", ["remember_fact", "recall_memories"], "all"),
    ("local_op::model switch fast gemini ollama", "Switch active AI model cleanly on request", "switch_model(model_name) -> verify active_provider and model", ["switch_model"], "all"),
    ("local_op::train brain learn improve skill", "Self-train adaptive brain from jobs and error lessons", "train_brain() or teach_si(task_pattern, solution_recipe)", ["train_brain", "teach_si"], "all"),
]

_MASTER_ERROR_LESSONS: list[tuple[str, str, str]] = [
    ("powershell valid statement separator &&", "using '&&' directly inside PowerShell 5.1", "Run with shell='cmd' or chain commands via ';' in PowerShell (auto-handled by run_terminal_command)."),
    ("unknown tool windows_tool approve action", "calling undeclared tool name like windows_tool:approve_action", "Invoke only declared tools in TOOL_MAP; Full Approval already executes actions without approval tools."),
    ("winget installer locked timeout msys2", "winget install failing due to running installer lock", "Inspect processes via list_running_processes(), terminate hung setup via Stop-Process, then install cleanly with --accept-package-agreements --accept-source-agreements."),
    ("g++ command not found term recognized", "compiling C++ when MinGW/MSYS2 is not in PATH", "Search common paths (C:\\\\msys64\\\\ucrt64\\\\bin, C:\\\\msys64\\\\mingw64\\\\bin) or install MSYS2 MinGW GCC cleanly."),
    ("launch_app not found app_name", "guessing vague display name in launch_app", "Call list_installed_apps(filter_text) to find the exact Start Menu name or exe path, then call launch_app()."),
    ("file path not found filenotfounderror", "passing unexpanded alias or wrong folder", "Use 'workspace', 'Desktop', 'Downloads', 'Documents', '~' or search first via fs_search(root_dir, query)."),
    ("deadline 9s minimum 10s invalid argument", "setting Gemini HttpOptions timeout under 10000ms", "Keep Gemini timeout >= 11000ms for compliant cloud requests."),
    ("ollama model auto not found", "passing literal 'auto' to Ollama API", "Resolve via router._pick_best_local_model() so Ollama receives a concrete installed model such as 'si-operator:latest' or 'qwen3:4b'."),
]


def train_jarvis_curriculum() -> dict[str, int]:
    """Seed & reinforce core JARVIS multi-domain playbooks and verified error fixes."""
    existing_keys = {s["pattern_key"] for s in storage.list_brain_skills(limit=200)}
    skills_seeded = 0
    for p_key, example, recipe, tools_used, bucket in _MASTER_CURRICULUM:
        if p_key not in existing_keys:
            storage.upsert_brain_skill(
                pattern_key=p_key,
                task_example=example,
                solution_recipe=recipe,
                tools_used=tools_used,
                time_bucket=bucket,
                succeeded=True,
            )
            skills_seeded += 1

    existing_sigs = {l["error_sig"] for l in storage.list_brain_lessons(limit=100)}
    lessons_seeded = 0
    for sig, failed_act, fix in _MASTER_ERROR_LESSONS:
        if sig not in existing_sigs:
            storage.upsert_brain_lesson(error_sig=sig, failed_action=failed_act, fix_recipe=fix)
            lessons_seeded += 1

    return {"skills_seeded": skills_seeded, "lessons_seeded": lessons_seeded}


def consolidate_and_train() -> dict[str, Any]:
    """Mine historical jobs & activity logs, apply master JARVIS curriculum, and recompute confidence."""
    curr = train_jarvis_curriculum()
    jobs = storage.list_jobs(limit=120)
    mined = 0
    existing_keys = {s["pattern_key"] for s in storage.list_brain_skills(limit=200)}
    for j in jobs:
        if j.get("status") != "completed":
            continue
        tools_list = j.get("tools") or []
        if not tools_list:
            continue
        p_key = _pattern_key(j.get("prompt", ""), j.get("route_tier", ""))
        steps_hint = " -> ".join(f"{t}(...)" for t in tools_list[:4])
        bucket = "all"
        created = str(j.get("created_at") or "")
        if "T" in created:
            try:
                hr = int(created.split("T")[1].split(":")[0])
                bucket = "morning" if 5 <= hr <= 11 else "afternoon" if 12 <= hr <= 16 else "evening" if 17 <= hr <= 21 else "night"
            except Exception:
                bucket = "all"
        if p_key not in existing_keys:
            storage.upsert_brain_skill(
                pattern_key=p_key,
                task_example=j.get("prompt") or j.get("title") or p_key,
                solution_recipe=steps_hint,
                tools_used=tools_list,
                time_bucket=bucket,
                succeeded=True,
            )
            existing_keys.add(p_key)
            mined += 1

    stats = storage.get_brain_stats()
    stats["newly_mined"] = mined + curr["skills_seeded"]
    stats["lessons_seeded"] = curr["lessons_seeded"]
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
