"""The safety policy shared by both engines: a command allowlist and path checks."""
import re
from pathlib import Path

FORBIDDEN = [";", "&", "|", ">", "<", "`", "$(", "\n"]

ALLOWED_COMMANDS = [
    "python --version", "python -m compileall -q .", "python -m pytest -q",
    "node --version", "npm run build", "npm test",
    "dotnet --version", "dotnet build", "dotnet test",
    "mvn -v", "mvn -q compile", "mvn -q test",
    "gradle --version", "gradle build -x test", "gradle test",
    "go version", "go build ./...", "go test ./...",
    "cargo --version", "cargo build", "cargo test",
    "git log", "git status",
]


def _is_absolute(arg: str) -> bool:
    return arg.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", arg) is not None


def check_command(command: str) -> tuple[bool, str]:
    """Return (True, "") if the command is allowed, else (False, reason)."""
    for bad in FORBIDDEN:
        if bad in command:
            shown = "\\n" if bad == "\n" else bad
            return False, f"contains a forbidden character: {shown}"
    normalized = " ".join(command.split())
    if not any(normalized == c or normalized.startswith(c + " ") for c in ALLOWED_COMMANDS):
        return False, "not in allowlist"
    for arg in normalized.split(" "):
        if _is_absolute(arg) or ".." in re.split(r"[/\\]", arg):
            return False, f"path outside project: {arg}"
    return True, ""


def resolve_inside(root: Path, path: str) -> Path:
    """Resolve path against root; raise ValueError if it is outside root."""
    root = root.resolve()
    resolved = (root / path).resolve()   # an absolute path replaces root here
    if resolved != root and root not in resolved.parents:
        raise ValueError("path is outside the project")
    return resolved
