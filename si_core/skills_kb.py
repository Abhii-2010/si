"""Structured AI Skill & Playbook Knowledge Base for reliable multi-step tool execution."""

from __future__ import annotations

import re

_PLAYBOOKS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\b(volume|mute|unmute|awaz|brightness|dim|bright|music|song|gaana|pause|play|next|lock|sleep|restart|shutdown|wifi|bluetooth|dark mode|light mode|focus|night|presentation|clean laptop|mode|battery)\b", re.I),
        (
            "[Skill: Single-Command Laptop Control]\n"
            "- Use `laptop_control(action, value)` for hardware/OS actions: set_volume, volume_up/down, mute/unmute, set_brightness, brightness_up/down, media_play_pause/next/prev, dark_mode/light_mode, open_setting(wifi|bluetooth|sound|display|battery|updates), lock_screen, sleep_laptop, restart_laptop, shutdown_laptop.\n"
            "- Use `run_laptop_mode(mode_name)` for compound modes: 'focus', 'night', 'presentation', 'coding', 'clean', 'morning'.\n"
            "- Always report the exact updated percentage or confirmation status returned by the tool."
        ),
    ),
    (
        re.compile(r"\b(code|debug|fix|error|bug|python|react|vite|js|ts|java|cpp|c\+\+|g\+\+|gcc|javac|build|test|compile|git|docker|project|website|script)\b", re.I),
        (
            "[Skill: Engineering, Build & Debug Loop]\n"
            "1. Inspect workspace/files via `fs_list` / `fs_read` / `git_tool` / `docker_tool`.\n"
            "2. Edit or create files cleanly via `fs_write` / `fs_mkdir`.\n"
            "3. Compile/run/test via `run_terminal_command`. If a compiler/CLI isn't in PATH (`g++`, `gcc`, `javac`, `node`), inspect common install paths (`C:\\msys64`, `Program Files`) or install via winget and verify with `--version`."
        ),
    ),
    (
        re.compile(r"\b(install|winget|setup|dependency|dependencies|package|sdk|compiler|mingw|vscode|chrome|nodejs|git)\b", re.I),
        (
            "[Skill: Autonomous App & Dependency Setup]\n"
            "- Prefer `install_app_winget(package_id_or_name)` or `run_terminal_command('winget install -e --id <ID> --accept-package-agreements --accept-source-agreements --silent')`.\n"
            "- If a previous installer is hung/locked (e.g., MSYS2/msiexec/winget), inspect running installers via `list_running_processes`, clean up locks via `run_terminal_command`, and verify final installation via `<tool> --version` or `list_installed_apps`."
        ),
    ),
    (
        re.compile(r"\b(file|folder|pdf|organize|downloads|desktop|documents|report|search|find|dhundo|saaf|move|copy|delete)\b", re.I),
        (
            "[Skill: File, Cleanup & PDF Intelligence]\n"
            "- Use `fs_search(root_dir, query, extension)` to locate PDFs/files across '~', 'Documents', 'Downloads', or 'Desktop'.\n"
            "- Use `fs_read` to extract PDF text or read code; `generate_pdf_report` to create formatted PDFs.\n"
            "- When asked to organize/clean up a folder, call `organize_folder(folder_path, dry_run=False)` directly unless the user explicitly asks for a preview first."
        ),
    ),
    (
        re.compile(r"\b(screen|screenshot|click|mouse|type|hotkey|window|focus|minimize|maximize|chrome|browser|form|youtube|google|web|search|research|weather|compare)\b", re.I),
        (
            "[Skill: Desktop Vision, Research & Browser Automation]\n"
            "- Use `capture_screen(question)` to inspect open windows before clicking coordinates with `mouse_action` or typing with `keyboard_action`.\n"
            "- Use `web_search` + `fetch_webpage` for verified, citation-backed facts; `browser_automate` for multi-step Chromium workflows; `open_web_url` to launch tabs directly."
        ),
    ),
    (
        re.compile(r"\b(train|brain|teach|memory|remember|task|todo|routine|briefing|morning|schedule|habits|learn)\b", re.I),
        (
            "[Skill: Adaptive Brain, Memory & Proactive Ops]\n"
            "- Use `remember_fact` for preferences/paths/stack, `recall_memories` to retrieve them, `add_task`/`create_routine` for recurring workflows, and `train_brain`/`teach_si` to consolidate or teach reusable recipes."
        ),
    ),
]


def retrieve_skill_context(prompt: str, compact: bool = False) -> str:
    """Return high-signal skill playbooks matching the user's command."""
    matched: list[str] = []
    for pattern, guide in _PLAYBOOKS:
        if pattern.search(prompt):
            matched.append(guide)
            if compact and len(matched) >= 2:
                break
    return "\n\n".join(matched)
