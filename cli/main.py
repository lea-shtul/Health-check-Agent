"""The `codehealth` command: validate input, run an engine, print progress and a summary, save the report."""
import importlib
import os
import re
from pathlib import Path

import typer
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel

ENGINES = {"langgraph": "api_agent.agent", "sdk": "sdk_agent.agent"}
SCORE_RE = re.compile(r"\*\*Score:\*\*\s*(\d+)/100\s*\((\w)\)")

app = typer.Typer(add_completion=False)
console = Console()


def _fail(message: str, code: int) -> None:
    """Print one red line and exit with the given code."""
    console.print(message, style="red", markup=False, highlight=False, soft_wrap=True)
    raise typer.Exit(code)


def _on_event(text: str) -> None:
    """Print one progress line per agent action."""
    if text.startswith("Blocked:"):
        console.print(f"✗ {text}", style="red", markup=False, highlight=False)
    else:
        console.print(f"→ {text}", markup=False, highlight=False)


@app.command()
def main(
    path: Path = typer.Argument(..., metavar="PATH", help="Folder of the project to check"),
    engine: str = typer.Option("sdk", help="langgraph or sdk"),
    output: Path | None = typer.Option(
        None, help="Where to save the report",
        show_default="HEALTH_REPORT_<engine>.md in the current directory"),
) -> None:
    """Run an AI agent over a code project and write a health report."""
    project = path.resolve()
    if not project.is_dir():
        _fail(f"Error: '{path}' does not exist or is not a folder", 2)
    if engine not in ENGINES:
        _fail(f"Error: unknown engine '{engine}' (use langgraph or sdk)", 2)
    report_path = (output or Path(f"HEALTH_REPORT_{engine}.md")).resolve()
    if report_path == project or project in report_path.parents:
        _fail(f"Error: the report path '{report_path}' is inside the checked project", 2)
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    if not os.environ.get("ANTHROPIC_API_KEY"):
        _fail("Error: ANTHROPIC_API_KEY is not set (add it to .env at the repo root)", 2)

    try:
        module = importlib.import_module(ENGINES[engine])
    except ModuleNotFoundError as e:
        if not ENGINES[engine].startswith(e.name or "?"):   # a real missing dependency
            raise
        _fail(f"Engine '{engine}' is not implemented yet", 1)

    try:
        result = module.run(project, _on_event)
    except RuntimeError as e:
        _fail(str(e), 1)

    report_path.write_text(result.report, encoding="utf-8")
    match = SCORE_RE.search(result.report)
    cost = "-" if result.cost_usd is None else f"${result.cost_usd:.4f}"
    console.print(Panel(
        f"Score:         {f'{match[1]}/100 ({match[2]})' if match else '-'}\n"
        f"Report:        {report_path}\n"
        f"Duration:      {result.duration_s:.1f} s\n"
        f"Input tokens:  {result.input_tokens:,}\n"
        f"Cached input:  {result.cached_input_tokens:,}\n"
        f"Output tokens: {result.output_tokens:,}\n"
        f"Tool calls:    {result.tool_calls}\n"
        f"Cost:          {cost}",
        title=f"CodeHealth – {engine}", expand=False, highlight=False))
