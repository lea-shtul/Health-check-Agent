"""The four hand-written tools of the LangGraph engine."""
import os
import re
import shlex
import shutil
import subprocess
from fnmatch import fnmatch
from pathlib import Path
from typing import Callable, Iterator

from langchain_core.tools import tool

from shared.config import IGNORED_DIRS
from shared.safety import check_command, resolve_inside

BLOCKED_PATH = "BLOCKED: path is outside the project"


def _walk(base: Path) -> Iterator[Path]:
    """Yield files under base in sorted order, skipping IGNORED_DIRS."""
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            yield Path(dirpath) / name


def _is_binary(file: Path) -> bool:
    with file.open("rb") as f:
        return b"\0" in f.read(1024)


def _read_lines(file: Path) -> list[str]:
    return file.read_text(encoding="utf-8", errors="replace").splitlines()


def make_tools(root: Path, on_event: Callable[[str], None]) -> list:
    """Return the four tools, bound to the project root and the progress callback."""

    def inside(path: str, action: str) -> Path | None:
        """Resolve path inside root and report the action; None (and a Blocked event) if outside."""
        try:
            resolved = resolve_inside(root, path)
        except ValueError:
            on_event(f"Blocked: {action} (path is outside the project)")
            return None
        on_event(action)
        return resolved

    @tool
    def list_files(path: str = ".") -> str:
        """List files recursively, one per line with its line count, skipping dependency and build folders."""
        base = inside(path, f"List {path}")
        if base is None:
            return BLOCKED_PATH
        entries = []
        for file in _walk(base):
            if len(entries) == 500:
                entries.append("... truncated")
                break
            rel = file.relative_to(root).as_posix()
            entries.append(f"{rel} (binary)" if _is_binary(file) else f"{rel} ({len(_read_lines(file))} lines)")
        return "\n".join(entries) or "No files."

    @tool
    def read_file(path: str, start_line: int = 1, max_lines: int = 300) -> str:
        """Read a text file with numbered lines. Read large files in parts with start_line; at most 300 lines per call."""
        file = inside(path, f"Read {path}")
        if file is None:
            return BLOCKED_PATH
        if not file.is_file():
            return f"ERROR: not a file: {path}"
        lines = _read_lines(file)
        start = max(start_line, 1)
        end = min(start + min(max_lines, 300) - 1, len(lines))
        numbered = [f"{n}: {lines[n - 1]}" for n in range(start, end + 1)]
        return "\n".join([f"{path} (lines {start}–{end} of {len(lines)})", *numbered])

    @tool
    def search_code(pattern: str, file_glob: str = "*") -> str:
        """Search text files for a case-insensitive Python regex. file_glob filters paths, e.g. '*.py'."""
        on_event(f"Search {pattern}")
        try:
            regex = re.compile(pattern, re.IGNORECASE)
        except re.error:
            return "ERROR: invalid regex"
        matches = []
        for file in _walk(root):
            rel = file.relative_to(root).as_posix()
            if not fnmatch(rel, file_glob) or _is_binary(file):
                continue
            for n, line in enumerate(_read_lines(file), 1):
                if regex.search(line):
                    matches.append(f"{rel}:{n}: {line.strip()}"[:200])
                    if len(matches) == 100:
                        return "\n".join(matches) + "\n... truncated"
        return "\n".join(matches) or "No matches."

    @tool
    def run_command(command: str) -> str:
        """Run an allowed build, test or version command in the project root. Returns the exit code and the end of the output."""
        allowed, reason = check_command(command)
        if not allowed:
            on_event(f"Blocked: {command} ({reason})")
            return f"BLOCKED: {reason}"
        on_event(f"Bash: {command}")
        args = shlex.split(command)
        executable = shutil.which(args[0])   # finds npm.cmd etc. on Windows
        if executable is None:
            return f"command not found: {args[0]}"
        try:
            proc = subprocess.run([executable, *args[1:]], cwd=root, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=180, shell=False)
        except subprocess.TimeoutExpired:
            return "TIMEOUT after 180s"
        return f"exit code {proc.returncode}\n{(proc.stdout + proc.stderr)[-4000:]}"

    return [list_files, read_file, search_code, run_command]
