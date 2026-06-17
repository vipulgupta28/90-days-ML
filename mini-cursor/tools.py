"""
tools.py — the capabilities the agent is allowed to use.

Each function does one concrete thing (read a file, write a file, run a
command, ...). They are deliberately written to be safe-ish: every path is
resolved relative to a fixed PROJECT_ROOT and is rejected if it escapes that
root, so the model cannot read or clobber files elsewhere on your machine.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

# Everything the agent does is sandboxed to the directory it is launched in.
PROJECT_ROOT = Path(os.getcwd()).resolve()

# Folders we never want to walk into when listing / searching.
IGNORE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", ".idea", ".vscode"}


def _safe_path(relative_path: str) -> Path:
    """Resolve a user/model supplied path and ensure it stays inside the root."""
    candidate = (PROJECT_ROOT / relative_path).resolve()
    if PROJECT_ROOT not in candidate.parents and candidate != PROJECT_ROOT:
        raise ValueError(f"Refusing to touch path outside the project: {relative_path}")
    return candidate


# --------------------------------------------------------------------------- #
# Read / understand the codebase
# --------------------------------------------------------------------------- #
def list_files(directory: str = ".") -> str:
    """Return a tree-ish listing of files under `directory`."""
    base = _safe_path(directory)
    if not base.exists():
        return f"Path does not exist: {directory}"

    lines: list[str] = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        rel_root = Path(root).relative_to(PROJECT_ROOT)
        depth = len(rel_root.parts)
        indent = "  " * depth
        if str(rel_root) != ".":
            lines.append(f"{indent}{rel_root.name}/")
        for f in sorted(files):
            lines.append(f"{indent}  {f}")
    return "\n".join(lines) if lines else "(empty)"


def read_file(path: str) -> str:
    """Return the full text content of a file (with line numbers)."""
    target = _safe_path(path)
    if not target.is_file():
        return f"Not a file: {path}"
    try:
        text = target.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # pragma: no cover
        return f"Could not read {path}: {exc}"
    numbered = "\n".join(f"{i + 1:>4} | {line}" for i, line in enumerate(text.splitlines()))
    return numbered or "(empty file)"


def search_code(query: str, extension: str = "") -> str:
    """Plain substring search across the project. `extension` like '.py' filters files."""
    hits: list[str] = []
    for root, dirs, files in os.walk(PROJECT_ROOT):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for f in files:
            if extension and not f.endswith(extension):
                continue
            fpath = Path(root) / f
            try:
                for n, line in enumerate(fpath.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                    if query in line:
                        rel = fpath.relative_to(PROJECT_ROOT)
                        hits.append(f"{rel}:{n}: {line.strip()}")
            except Exception:
                continue
    if not hits:
        return f"No matches for {query!r}."
    return "\n".join(hits[:200])


# --------------------------------------------------------------------------- #
# Generate / edit code
# --------------------------------------------------------------------------- #
def write_file(path: str, content: str) -> str:
    """Create or fully overwrite a file with `content`."""
    target = _safe_path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Wrote {len(content)} chars to {path}"


def edit_file(path: str, old_text: str, new_text: str) -> str:
    """Replace the first exact occurrence of `old_text` with `new_text`."""
    target = _safe_path(path)
    if not target.is_file():
        return f"Not a file: {path}"
    text = target.read_text(encoding="utf-8")
    if old_text not in text:
        return f"old_text not found in {path}. Read the file first and copy the exact snippet."
    target.write_text(text.replace(old_text, new_text, 1), encoding="utf-8")
    return f"Edited {path}"


# --------------------------------------------------------------------------- #
# Execute commands
# --------------------------------------------------------------------------- #
def run_command(command: str) -> str:
    """Run a shell command in the project root and return combined output."""
    try:
        proc = subprocess.run(
            command,
            shell=True,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
    except subprocess.TimeoutExpired:
        return "Command timed out after 120s."
    out = proc.stdout or ""
    err = proc.stderr or ""
    return f"exit code: {proc.returncode}\n--- stdout ---\n{out}\n--- stderr ---\n{err}".strip()
