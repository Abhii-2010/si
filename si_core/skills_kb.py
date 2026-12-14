"""Structured AI Skill & Playbook Knowledge Base for reliable multi-step tool execution."""

from __future__ import annotations

import re

_PLAYBOOKS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"\b(volume|mute|unmute|awaz|brightness|dim|bright|music|song|gaana|pause|play|next|lock|sleep|restart|shutdown|wifi|bluetooth|dark mode|light mode|focus|night|presentation|clean laptop|mode)\b", re.I),
        (
            "[Skill: Single-Command Laptop Control]\n"
            "- Use `laptop_control(action, value)` for hardware/OS actions: set_volume, volume_up/down, mute/unmute, set_brightness, brightness_up/down, media_play_pause/next/prev, dark_mode/light_mode, open_setting(wifi|bluetooth|sound|display|battery|updates), lock_screen, sleep_laptop, restart_laptop, shutdown_laptop.\n"
            "- Use `run_laptop_mode(mode_name)` for compound modes: 'focus', 'night', 'presentation', 'coding', 'clean', 'morning'.\n"
            "- Always report the exact updated percentage or confirmation status returned by the tool."
        ),
    ),
    (
        re.compile(r"\b(code|debug|fix|error|bug|python|react|vite|js|ts|java|cpp|build|test|git|docker|project|website|script)\b", re.I),
        (
            "[Skill: Engineering & DevOps Loop]\n"
            "1. Inspect files first with `fs_list` / `fs_read` or `git_tool` / `docker_tool`.\n"
            "2. Apply clean edits via `fs_write`.\n"
            "3. ALWAYS run syntax checks, builds, or tests via `run_terminal_command` to verify before reporting success."
        ),
    ),
    (
        re.compile(r"\b(file|folder|pdf|organize|downloads|desktop|documents|report|search|find|dhundo|saaf|move|copy|delete)\b", re.I),
        (
            "[Skill: File & Document Intelligence]\n"
            "- Use `fs_search(root_dir, query, extension)` to locate PDFs/files across '~', 'Documents', 'Downloads', or 'Desktop'.\n"
            "- Use `fs_read` to extract PDF text or read code; `generate_pdf_report` to create formatted PDFs.\n"
            "- When asked to organize/clean up a folder, call `organize_folder(folder_path, dry_run=False)` directly unless the user explicitly asks for a preview first."
        ),
    ),
    (
        re.compile(r"\b(screen|screenshot|click|mouse|type|hotkey|window|focus|minimize|maximize|chrome|browser|form|youtube|google|web|search|research)\b", re.I),
        (
            "[Skill: Desktop Vision & Browser Automation]\n"
            "- Use `capture_screen(question)` to inspect open windows before clicking coordinates with `mouse_action` or typing with `keyboard_action`.\n"
            "- Use `web_search` + `fetch_webpage` for verified research; `browser_automate` for multi-step Chrome/Edge workflows; `open_web_url` to open tabs directly."
        ),
    ),
]


def retrieve_skill_context(prompt: str, compact: bool = False) -> str:
    """Return high-signal skill playbooks matching the user's command."""
    matched: list[str] = []
    for pattern, guide in _PLAYBOOKS:
        if pattern.search(prompt):
            matched.append(guide)
            if compact and len(matched) >= 1:
                break
    return "\n\n".join(matched)
