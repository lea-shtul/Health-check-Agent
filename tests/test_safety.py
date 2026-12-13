"""Unit tests for shared/safety.py."""
from pathlib import Path

import pytest

from shared.safety import check_command, resolve_inside


@pytest.mark.parametrize("command", [
    "python -m pytest -q", "npm test", "go build ./...", "  dotnet   build  ",
])
def test_allowed(command: str) -> None:
    assert check_command(command) == (True, "")


@pytest.mark.parametrize("command, reason", [
    ("npm install", "not in allowlist"),
    ("rm -rf .", "not in allowlist"),
    ("dotnet build; rm x", "contains a forbidden character: ;"),
    ("cat x | sh", "contains a forbidden character: |"),
    ("python -m pytest -q ../other", "path outside project: ../other"),
    ("python -m pytest -q C:\\other", "path outside project: C:\\other"),
    ("python -m pytest -q /etc", "path outside project: /etc"),
])
def test_blocked(command: str, reason: str) -> None:
    assert check_command(command) == (False, reason)


def test_resolve_inside_accepts_relative(tmp_path: Path) -> None:
    assert resolve_inside(tmp_path, "src/a.py") == (tmp_path / "src" / "a.py").resolve()


def test_resolve_inside_rejects_parent(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="path is outside the project"):
        resolve_inside(tmp_path, "../secret.txt")


def test_resolve_inside_rejects_absolute_outside(tmp_path: Path) -> None:
    root = tmp_path / "project"
    with pytest.raises(ValueError, match="path is outside the project"):
        resolve_inside(root, str(tmp_path / "other" / "x.py"))
