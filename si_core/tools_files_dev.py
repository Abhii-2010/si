"""File system, PDF/report generation, terminal execution, Git, and Docker tools."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from pypdf import PdfReader
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from si_core import safety, storage

BASE_DIR = storage.BASE_DIR
OUTPUTS_DIR = storage.OUTPUTS_DIR

_FOLDER_ALIASES = {
    "desktop": Path.home() / "Desktop",
    "downloads": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "home": Path.home(),
    "outputs": OUTPUTS_DIR,
    "workspace": BASE_DIR,
    ".": BASE_DIR,
}

_EXT_CATEGORIES = {
    "PDFs": {".pdf"},
    "Documents": {".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".csv", ".xlsx", ".xls", ".pptx"},
    "Images": {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico"},
    "Videos": {".mp4", ".mkv", ".mov", ".avi", ".webm"},
    "Audio": {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "Installers": {".exe", ".msi", ".msix", ".bat"},
    "Code": {".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".cpp", ".c", ".h", ".html", ".css", ".json", ".yaml", ".yml"},
}


def _resolve_user_path(raw_path: str) -> Path:
    s = (raw_path or ".").strip()
    low = s.lower()
    if low in _FOLDER_ALIASES:
        return _FOLDER_ALIASES[low].resolve()
    if s == "~" or s.startswith(("~/", "~\\")):
        rel = s[2:] if len(s) > 1 else ""
        return (Path.home() / rel).resolve()
    p = Path(os.path.expandvars(s)).expanduser()
    if not p.is_absolute():
        p = (BASE_DIR / p).resolve()
    else:
        p = p.resolve()
    return p


def fs_list(path: str = ".", pattern: str = "*", recursive: bool = False) -> dict[str, Any]:
    """List files and directories inside any path or alias ('workspace', 'Desktop', 'Downloads', 'Documents', 'outputs')."""
    try:
        target = _resolve_user_path(path)
        if not target.exists() or not target.is_dir():
            return {"ok": False, "error": f"Directory not found: {target}"}
        ignored = {"node_modules", ".git", "__pycache__", ".venv"}
        items: list[dict[str, Any]] = []
        iterator = target.rglob(pattern or "*") if recursive else target.glob(pattern or "*")
        for item in iterator:
            if any(part in ignored for part in item.parts):
                continue
            items.append(
                {
                    "name": item.name,
                    "path": str(item),
                    "type": "dir" if item.is_dir() else "file",
                    "size_bytes": item.stat().st_size if item.is_file() else 0,
                }
            )
            if len(items) >= 120:
                break
        return {"ok": True, "directory": str(target), "count": len(items), "items": items}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_search(root_dir: str = "~", query: str = "", extension: str = "", max_results: int = 50) -> dict[str, Any]:
    """Search files by name substring and/or extension (e.g. extension='.pdf') under a root directory or alias."""
    try:
        root = _resolve_user_path("home" if root_dir.strip() == "~" else root_dir)
        if not root.exists():
            return {"ok": False, "error": f"Root directory not found: {root}"}
        q = query.strip().lower()
        ext = extension.strip().lower()
        if ext and not ext.startswith("."):
            ext = "." + ext
        ignored = {"node_modules", ".git", "__pycache__", ".venv", "AppData"}
        matches: list[dict[str, Any]] = []
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ignored and not d.startswith(".")]
            for fn in filenames:
                low = fn.lower()
                if q and q not in low:
                    continue
                if ext and not low.endswith(ext):
                    continue
                full = Path(dirpath) / fn
                try:
                    size = full.stat().st_size
                except OSError:
                    size = 0
                matches.append({"name": fn, "path": str(full), "size_bytes": size})
                if len(matches) >= max(1, min(int(max_results), 100)):
                    return {"ok": True, "root": str(root), "count": len(matches), "matches": matches}
        return {"ok": True, "root": str(root), "count": len(matches), "matches": matches}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_read(path: str, max_lines: int = 200) -> dict[str, Any]:
    """Read text, code, JSON, CSV, or PDF files cleanly."""
    try:
        target = _resolve_user_path(path)
        if not target.exists() or not target.is_file():
            return {"ok": False, "error": f"File not found: {target}"}
        if safety.is_protected_path(target):
            return {"ok": False, "error": f"Access denied to protected file: {target}"}

        if target.suffix.lower() == ".pdf":
            reader = PdfReader(str(target))
            pages_text: list[str] = []
            for idx, page in enumerate(reader.pages[:25]):
                pages_text.append(f"--- Page {idx + 1} ---\n{(page.extract_text() or '').strip()}")
            full_text = "\n\n".join(pages_text)
            return {
                "ok": True,
                "path": str(target),
                "pages": len(reader.pages),
                "content": full_text[:12000],
            }

        if target.stat().st_size > 512_000:
            return {"ok": False, "error": "File exceeds 512 KB text read limit."}
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        limit = max(1, min(int(max_lines), 400))
        return {
            "ok": True,
            "path": str(target),
            "total_lines": len(lines),
            "content": "\n".join(lines[:limit]),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_write(path: str, content: str, append: bool = False) -> dict[str, Any]:
    """Create or update a file at the given path (creates parent folders automatically)."""
    try:
        target = _resolve_user_path(path)
        if safety.is_protected_path(target):
            return {"ok": False, "error": f"Protected path blocked: {target}"}
        target.parent.mkdir(parents=True, exist_ok=True)
        if append and target.exists():
            with target.open("a", encoding="utf-8") as f:
                f.write(content)
        else:
            target.write_text(content, encoding="utf-8")
        return {
            "ok": True,
            "path": str(target),
            "bytes": len(content.encode("utf-8")),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_mkdir(path: str) -> dict[str, Any]:
    """Create a directory (including any missing parent folders)."""
    try:
        target = _resolve_user_path(path)
        if safety.is_protected_path(target):
            return {"ok": False, "error": f"Protected path blocked: {target}"}
        target.mkdir(parents=True, exist_ok=True)
        return {"ok": True, "path": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_copy_or_move(src: str, dst: str, mode: str = "move") -> dict[str, Any]:
    """Copy or move a file or folder from src to dst."""
    try:
        s = _resolve_user_path(src)
        d = _resolve_user_path(dst)
        if not s.exists():
            return {"ok": False, "error": f"Source not found: {s}"}
        if safety.is_protected_path(s) or safety.is_protected_path(d):
            return {"ok": False, "error": "Protected path blocked."}
        d.parent.mkdir(parents=True, exist_ok=True)
        if mode.strip().lower() == "copy":
            if s.is_dir():
                shutil.copytree(s, d, dirs_exist_ok=True)
            else:
                shutil.copy2(s, d)
        else:
            shutil.move(str(s), str(d))
        return {"ok": True, "mode": mode, "src": str(s), "dst": str(d)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def fs_delete(path: str) -> dict[str, Any]:
    """Permanently delete a file or folder (requires explicit user approval)."""
    try:
        target = _resolve_user_path(path)
        if not target.exists():
            return {"ok": False, "error": f"Path not found: {target}"}
        if safety.is_protected_path(target) or target == Path.home().resolve() or target == BASE_DIR.resolve():
            return {"ok": False, "error": f"Refusing to delete critical directory: {target}"}
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
        return {"ok": True, "deleted": str(target)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def organize_folder(folder_path: str = "Downloads", dry_run: bool = True) -> dict[str, Any]:
    """Organize files in a folder into categorized subfolders (PDFs, Documents, Images, Archives, Code, Installers).

    Args:
        folder_path: Folder path or alias ('Downloads', 'Desktop', 'Documents').
        dry_run: When True, previews planned moves without touching files. Set False (approval required) to move files.
    """
    try:
        folder = _resolve_user_path(folder_path)
        if not folder.exists() or not folder.is_dir():
            return {"ok": False, "error": f"Folder not found: {folder}"}

        plan: list[dict[str, str]] = []
        for item in folder.iterdir():
            if not item.is_file() or item.name.startswith("."):
                continue
            ext = item.suffix.lower()
            category = "Other"
            for cat, exts in _EXT_CATEGORIES.items():
                if ext in exts:
                    category = cat
                    break
            dest = folder / category / item.name
            plan.append({"file": item.name, "category": category, "dest": str(dest)})

        if dry_run:
            return {"ok": True, "dry_run": True, "folder": str(folder), "planned_moves": len(plan), "preview": plan[:60]}

        moved = 0
        for entry in plan:
            src_file = folder / entry["file"]
            dest_file = Path(entry["dest"])
            dest_file.parent.mkdir(parents=True, exist_ok=True)
            if not dest_file.exists():
                shutil.move(str(src_file), str(dest_file))
                moved += 1
        return {"ok": True, "dry_run": False, "folder": str(folder), "moved_count": moved}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def generate_pdf_report(filename: str, title: str, body_markdown: str) -> dict[str, Any]:
    """Generate a professionally formatted PDF document inside si_data/outputs/."""
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", Path(filename).name)
    if not safe_name.lower().endswith(".pdf"):
        safe_name += ".pdf"
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = (OUTPUTS_DIR / safe_name).resolve()

    try:
        doc = SimpleDocTemplate(str(out_path), pagesize=LETTER)
        styles = getSampleStyleSheet()
        story: list[Any] = []

        safe_title = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        story.append(Paragraph(safe_title, styles["Title"]))
        story.append(Spacer(1, 14))

        for raw_line in body_markdown.splitlines():
            line = raw_line.strip()
            if not line:
                story.append(Spacer(1, 8))
                continue
            esc = line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            esc = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc)
            if line.startswith("### "):
                story.append(Paragraph(esc[4:], styles["Heading3"]))
            elif line.startswith("## "):
                story.append(Paragraph(esc[3:], styles["Heading2"]))
            elif line.startswith("# "):
                story.append(Paragraph(esc[2:], styles["Heading1"]))
            elif line.startswith(("- ", "* ")):
                story.append(Paragraph(f"&bull; {esc[2:]}", styles["BodyText"]))
            else:
                story.append(Paragraph(esc, styles["BodyText"]))
            story.append(Spacer(1, 4))

        doc.build(story)
        return {
            "ok": True,
            "filename": safe_name,
            "path": str(out_path),
            "download_url": f"/api/outputs/{safe_name}",
            "bytes": out_path.stat().st_size,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_terminal_command(
    command: str,
    cwd: str = ".",
    shell: str = "powershell",
    timeout: int = 60,
) -> dict[str, Any]:
    """Execute a PowerShell or CMD command for development, builds, testing, installs, or diagnostics.

    Args:
        command: Command string to execute.
        cwd: Working directory path or alias ('workspace', 'Desktop', 'Downloads', 'Documents', '~').
        shell: 'powershell' or 'cmd'.
        timeout: Timeout in seconds (default 60, max 300).
    """
    from si_core import brain

    work_dir = _resolve_user_path(cwd)
    if not work_dir.exists() or not work_dir.is_dir():
        return {"ok": False, "error": f"Working directory not found: {work_dir}"}

    t_sec = max(1, min(int(timeout), 300))
    use_shell = shell.strip().lower()
    has_chain_ops = "&&" in command or "||" in command
    looks_like_ps = bool(
        re.search(r"(\$[A-Za-z_]|Get-|Set-|New-|Start-|Stop-|Invoke-|Select-|Where-|Remove-|Write-Host|Test-Path)", command, re.I)
    )

    if use_shell == "cmd" or (has_chain_ops and not looks_like_ps):
        args = ["cmd.exe", "/c", command]
    else:
        ps_cmd = f"[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; {command}"
        args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd]

    env = os.environ.copy()
    venv_scripts = BASE_DIR / ".venv" / "Scripts"
    if venv_scripts.exists():
        env["PATH"] = f"{venv_scripts}{os.pathsep}{env.get('PATH', '')}"
        env["VIRTUAL_ENV"] = str(BASE_DIR / ".venv")

    proc = subprocess.Popen(
        args,
        cwd=str(work_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    safety.register_process(proc)
    try:
        stdout, stderr = proc.communicate(timeout=t_sec)
        ok = proc.returncode == 0
        out: dict[str, Any] = {
            "ok": ok,
            "exit_code": proc.returncode,
            "cwd": str(work_dir),
            "stdout": stdout[-6000:],
            "stderr": stderr[-3000:],
        }
        if not ok:
            fix_hint = brain.find_fix_for_error(f"{stderr}\n{stdout}")
            if fix_hint:
                out["brain_fix_hint"] = fix_hint
        return out
    except subprocess.TimeoutExpired:
        proc.kill()
        return {"ok": False, "error": f"Command timed out after {t_sec}s."}
    finally:
        safety.unregister_process(proc)


def git_tool(action: str = "status", repo_path: str = ".") -> dict[str, Any]:
    """Run read-only Git diagnostics: 'status', 'log', 'diff', or 'branch'."""
    act = action.strip().lower()
    cmd_map = {
        "status": "git status --short --branch",
        "log": "git log -n 10 --oneline",
        "diff": "git diff --stat",
        "branch": "git branch -a",
    }
    cmd = cmd_map.get(act)
    if not cmd:
        return {"ok": False, "error": f"Unsupported git action: {action}"}
    return run_terminal_command(cmd, cwd=repo_path, shell="cmd", timeout=15)


def docker_tool(action: str = "ps", target: str = "") -> dict[str, Any]:
    """Inspect Docker environment: 'ps', 'images', 'info', 'logs', or 'compose_ps'."""
    if not shutil.which("docker"):
        return {"ok": False, "error": "Docker CLI not found in PATH."}
    act = action.strip().lower()
    if act == "ps":
        return run_terminal_command("docker ps -a", shell="cmd", timeout=15)
    if act == "images":
        return run_terminal_command("docker images", shell="cmd", timeout=15)
    if act == "info":
        return run_terminal_command("docker info", shell="cmd", timeout=15)
    if act == "compose_ps":
        return run_terminal_command("docker compose ps", shell="cmd", timeout=15)
    if act == "logs":
        if not target.strip():
            return {"ok": False, "error": "Container name or ID required for logs."}
        safe_target = re.sub(r"[^a-zA-Z0-9_.-]", "", target.strip())
        return run_terminal_command(f"docker logs --tail 60 {safe_target}", shell="cmd", timeout=15)
    return {"ok": False, "error": f"Unsupported docker action: {action}"}
