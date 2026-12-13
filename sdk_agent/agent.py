"""Variant 2: the CodeHealth agent on the Claude Agent SDK, with safety hooks."""
import asyncio
import time
from pathlib import Path
from typing import Any, Callable

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, HookMatcher, ResultMessage,
                              ToolUseBlock, query)

from shared.config import MAX_TURNS, MODEL, RunResult
from shared.prompt import SYSTEM_PROMPT, build_task
from shared.safety import check_command, resolve_inside


def _deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def _describe(block: ToolUseBlock, project_path: Path) -> str:
    """One progress line for a tool call."""
    args = block.input
    if block.name == "Read":
        path = args.get("file_path", "")
        try:
            path = (project_path / path).resolve().relative_to(project_path).as_posix()
        except ValueError:
            pass   # outside the project: show as given
        return f"Read {path}"
    if block.name in ("Glob", "Grep"):
        return f"{block.name} {args.get('pattern', '')}"
    if block.name == "Bash":
        return f"Bash: {args.get('command', '')}"
    return block.name


def run(project_path: Path, on_event: Callable[[str], None]) -> RunResult:
    """Audit the project and return the report with usage numbers."""

    async def guard_bash(input_data: dict, tool_use_id: str | None, context: Any) -> dict:
        command = input_data["tool_input"]["command"]
        allowed, reason = check_command(command)
        if allowed:
            return {}
        on_event(f"Blocked: {command} ({reason})")
        return _deny(reason)

    async def guard_paths(input_data: dict, tool_use_id: str | None, context: Any) -> dict:
        tool_input = input_data["tool_input"]
        value = tool_input.get("file_path") or tool_input.get("path")
        if value:
            try:
                resolve_inside(project_path, value)
            except ValueError as e:
                on_event(f"Blocked: {input_data['tool_name']} {value} ({e})")
                return _deny(str(e))
        return {}

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        model=MODEL,
        cwd=str(project_path),
        max_turns=MAX_TURNS,
        allowed_tools=["Read", "Glob", "Grep", "Bash"],          # auto-approved
        disallowed_tools=["Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch", "Agent",
                      "PowerShell"],
        permission_mode="dontAsk",     # anything not pre-approved is denied, never prompted
        setting_sources=[],            # do not load the checked project's .claude/ settings or CLAUDE.md
        hooks={"PreToolUse": [
            HookMatcher(matcher="Bash", hooks=[guard_bash], on_failure="block"),
            HookMatcher(matcher="Read|Glob|Grep", hooks=[guard_paths], on_failure="block"),
        ]},
    )
    result: dict = {}

    async def _run() -> None:
        tool_calls = 0
        async for message in query(prompt=build_task("sdk", project_path.name), options=options):
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        tool_calls += 1
                        on_event(_describe(block, project_path))
            elif isinstance(message, ResultMessage):
                if message.subtype != "success":
                    raise RuntimeError(f"Agent stopped: {message.subtype}")
                usage = message.usage or {}
                result.update(
                    report=(message.result or "").strip(),
                    input_tokens=usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0)
                    + usage.get("cache_read_input_tokens", 0),
                    cached_input_tokens=usage.get("cache_read_input_tokens", 0),
                    output_tokens=usage["output_tokens"],
                    cost_usd=message.total_cost_usd,
                    tool_calls=tool_calls,
                )

    start = time.perf_counter()
    asyncio.run(_run())
    return RunResult(duration_s=time.perf_counter() - start, **result)
