"""Settings and the result type shared by both engines."""
from dataclasses import dataclass

MODEL = "claude-sonnet-5-5"   # same model for both engines
MAX_TURNS = 40                # max agent turns (model calls) per run
IGNORED_DIRS = {".git", "node_modules", "bin", "obj", "dist", "build", "target",
                ".venv", "venv", "__pycache__", ".pytest_cache", ".idea", ".vscode"}


@dataclass
class RunResult:
    report: str               # the report markdown
    duration_s: float
    input_tokens: int         # including cache reads/writes
    cached_input_tokens: int  # cache reads only (already included in input_tokens)
    output_tokens: int
    tool_calls: int
    cost_usd: float | None    # None when the engine does not report it
