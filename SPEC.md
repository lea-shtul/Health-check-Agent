# CodeHealth – Agent Specification

Dec 13, 2026 · @Lea Shtul

## 1. Overview

CodeHealth is a command-line tool that runs an AI agent over a code project in any language and returns a health report: a score, findings by severity, and recommendations.

The same agent is built twice to measure what the Claude Agent SDK saves compared to building by hand:

- **Variant 1 – `langgraph`:** LangGraph + `langchain-anthropic`. Tools, agent loop and safety are written by hand.
- **Variant 2 – `sdk`:** Claude Agent SDK (`claude-agent-sdk`). Tools and agent loop are built in.

Both variants use the same Claude model, the same system prompt, the same safety policy and the same report format. Any difference in results therefore comes from the framework, not from the model or the instructions.

**Instructions for Claude Code:** implement the build plan in section 13 one stage at a time. Stop after each stage, report what was built and how the acceptance checks went, and wait for approval before the next stage. Every decision needed is in this document; do not add features, files or dependencies that are not listed.

**Code style:** Python 3.11+, type hints, plain functions over classes (dataclasses are fine), short docstrings, no logging framework, no extra abstraction layers. Keep every file as short as the requirements allow. All code, comments, prompts, reports and docs are in English.

## 2. CLI usage

One command, `codehealth`, takes a project path and an engine:

```bash
codehealth ./my-project                        # default engine: sdk
codehealth ./my-project --engine langgraph
codehealth ./my-project --engine sdk --output my-report.md
```

| Argument / option | Required | Default | Meaning |
| --- | --- | --- | --- |
| `PATH` | yes | – | Folder of the project to check |
| `--engine` | no | `sdk` | `langgraph` or `sdk` |
| `--output` | no | `HEALTH_REPORT_<engine>.md` in the current directory | Where to save the report |

The report is never written inside the checked project, so it cannot pollute it and the two engines never overwrite each other. If the resolved output path is inside the checked project (for example `codehealth .`, or `--output` pointing into it), the CLI exits with code 2 and one red error line before running the agent.

**While running**, the CLI prints one line per agent action, for example `→ Read inventory/service.py`, `→ Bash: python -m pytest`, `✗ Blocked: npm install (not in allowlist)`.

**At the end**, it prints a summary panel: score and grade, report path, duration in seconds, input tokens, cached input tokens (cache reads, included in input tokens), output tokens, tool calls, and cost in USD (`-` when the engine does not report cost).

**Errors** (exit code 2, one red line, no traceback): the path does not exist or is not a folder; the engine name is unknown; the output path is inside the checked project; `ANTHROPIC_API_KEY` is not set.

**Setup:** `pip install -e .` once inside a virtual environment, and `codehealth` works from any terminal. The key is read from a `.env` file at the repo root (`ANTHROPIC_API_KEY=...`) with `python-dotenv`.

## 3. Project structure and the engine contract

The repo has exactly these files. Each folder owns one thing: the two agents sit side by side, shared rules live in `shared/`, and CLI plumbing is isolated in `cli/`.

```text
codehealth/
├── pyproject.toml            # package metadata, dependencies, `codehealth` entry point
├── .env.example              # ANTHROPIC_API_KEY=
├── .gitignore                # .env, .venv/, __pycache__/, *.egg-info/, HEALTH_REPORT_*.md
├── README.md                 # written in stage 4
├── COMPARISON.md             # filled in stage 4
│
├── api_agent/                # Variant 1: LangGraph
│   ├── __init__.py           # empty
│   ├── tools.py              # the 4 hand-written tools
│   └── agent.py              # the graph + run()
│
├── sdk_agent/                # Variant 2: Claude Agent SDK
│   ├── __init__.py           # empty
│   └── agent.py              # options, hooks + run()
│
├── shared/                   # identical for both variants
│   ├── __init__.py           # empty
│   ├── config.py             # MODEL, MAX_TURNS, IGNORED_DIRS, RunResult
│   ├── prompt.py             # SYSTEM_PROMPT (incl. report template), build_task()
│   └── safety.py             # command allowlist + path checks
│
├── cli/                      # plumbing, not agent logic
│   ├── __init__.py           # empty
│   └── main.py               # Typer app, progress output, summary, saving the report
│
├── tests/
│   └── test_safety.py        # unit tests for shared/safety.py
│
└── examples/
    ├── EXPECTED_FINDINGS.md  # answer key, kept OUTSIDE the sick project
    └── sick-project/         # section 10
```

### Dependencies (`pyproject.toml`)

`typer`, `rich`, `python-dotenv`, `langgraph`, `langchain-anthropic`, `claude-agent-sdk`, and `pytest` as a dev extra. No version pins beyond `>=` the latest major. Build backend: setuptools, packages `api_agent`, `sdk_agent`, `shared`, `cli`. Entry point: `codehealth = "cli.main:app"`.

### `shared/config.py`

```python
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
```

### The contract

Each engine exposes exactly one public function, with the same signature in `api_agent/agent.py` and `sdk_agent/agent.py`:

```python
def run(project_path: Path, on_event: Callable[[str], None]) -> RunResult
```

- `project_path` is absolute and already validated by the CLI.
- `on_event` is called once per tool call with a one-line description (`"Read inventory/service.py"`, `"Bash: python -m pytest"`, `"Blocked: npm install (not in allowlist)"`). The CLI decides how to print it.
- `run()` is synchronous. The SDK engine wraps its async code with `asyncio.run()` inside `run()`.

The CLI imports the chosen engine lazily (`importlib` inside the command), so running `--engine langgraph` never imports the SDK and vice versa.

## 4. Agent workflow and language detection

The agent works in four phases. It is never told the project's language: it detects it and plans its steps from what it finds.

1. **Discover:** list the project tree (ignoring `IGNORED_DIRS`) and read the marker files to detect language(s) and framework.
2. **Plan:** pick the build and test commands for the detected stack from the table below, and check the toolchain is installed with its version command.
3. **Check:** run the six checks in section 5. When a command fails, read the error output and open the files it points to, so the finding explains the cause, not just the symptom.
4. **Report:** return the report in the exact format of section 6 as the final message, and nothing else.

### Detection table

| Marker file(s) | Stack | Version check | Build | Tests |
| --- | --- | --- | --- | --- |
| `pyproject.toml`, `requirements.txt`, `setup.py` | Python | `python --version` | `python -m compileall -q .` | `python -m pytest -q` |
| `package.json` | Node.js / TypeScript | `node --version` | `npm run build` (only if a `build` script exists) | `npm test` (only if a `test` script exists) |
| `*.sln`, `*.csproj` | .NET | `dotnet --version` | `dotnet build` | `dotnet test` |
| `pom.xml` | Java (Maven) | `mvn -v` | `mvn -q compile` | `mvn -q test` |
| `build.gradle`, `build.gradle.kts` | Java/Kotlin (Gradle) | `gradle --version` | `gradle build -x test` | `gradle test` |
| `go.mod` | Go | `go version` | `go build ./...` | `go test ./...` |
| `Cargo.toml` | Rust | `cargo --version` | `cargo build` | `cargo test` |

Rules:

- **Several stacks** (for example a .NET API plus a React client): check each one, and group findings by stack in the report.
- **No marker file:** the stack is `unknown`. Skip build and tests (one Info finding), and still run the static checks (secrets, TODOs, README, size).
- **Toolchain missing** (version check fails): skip build and tests for that stack with one Info finding, `<tool> is not installed, build and tests were not run`. Do not try to install anything.
- **Dependencies missing** (for example no `node_modules`): do not install them. Record one Medium finding, `Tests could not run: dependencies are not installed`, quoting the first error line.
- Only commands from the allowlist (section 9) may run. If one is blocked, continue without it; do not try to work around the block.

## 5. Checks and scoring

The agent runs exactly six checks. Each finding gets one severity, and the score is computed from the severities.

| # | Check | How | Finding and severity |
| --- | --- | --- | --- |
| 1 | Build | Build command for the stack | Build fails → **Critical**, with the first error and the file/line it names |
| 2 | Tests | Test command for the stack | Any test fails → **High**, one finding listing every failing test and why it fails. No tests found → **Medium** |
| 3 | Hardcoded secrets | Search for passwords, API keys, tokens, connection strings with credentials, private keys (assignments to names like `password`, `secret`, `api_key`, `token`, plus `-----BEGIN` keys). Ignore `.env.example`, empty values and obvious placeholders (`<your-key>`, `xxx`, `changeme`) | Each file with a real-looking secret → **Critical**. Show the variable name and line, mask the value (first 4 characters + `****`) |
| 4 | TODO / FIXME / HACK | Search comments for `TODO`, `FIXME`, `HACK` | One **Low** finding listing every match as `file:line – text` |
| 5 | README | Look for `README*` at the project root | Missing → **Medium**. Present but no setup or run instructions → **Low** |
| 6 | Size | Line counts of source files, and the longest functions/methods in the largest files | File over 400 lines or function over 60 lines → **Low** each. Report at most the 3 worst |

Skipped work (missing toolchain, unknown stack) is an **Info** finding.

### Score

Start at 100 and subtract per finding: Critical −25, High −15, Medium −8, Low −3, Info 0. The minimum is 0.

| Score | Grade |
| --- | --- |
| 90–100 | A |
| 75–89 | B |
| 60–74 | C |
| 40–59 | D |
| 0–39 | F |

The agent writes the arithmetic in the report (for example `100 − 25 − 15 − 8 − 3 − 3 = 46`) so it can be checked.

## 6. Report format and system prompt

The agent's final message is the report and nothing else: no preface, no closing remarks, no code fence around it. The CLI saves it as-is and reads the score from the `**Score:**` line with the regex `\*\*Score:\*\*\s*(\d+)/100\s*\((\w)\)` (prints `-` if it does not match).

### Report template

```markdown
# Code Health Report: <project folder name>

**Stack:** <detected stack(s)>  |  **Engine:** <langgraph | sdk>

## Score calculation
100 − <deduction> (<short finding name>) − ... = <n>
(one term per finding, for example: 100 − 25 (secrets) − 15 (failing test) − 8 (no README) − 3 (long function) − 3 (TODOs) = 46)

**Score:** <n>/100 (<grade>)

## Summary
<2–3 sentences: overall state and the most important fix>

## Findings

### Critical
- **<title>** – `<file>:<line>`
  <what is wrong, why it matters, how to fix it>

### High
...
### Medium
...
### Low
...
### Info
...

## Checks run
| Check | Command / method | Result |
|---|---|---|
| Build | `<command>` | passed / failed / skipped |
| Tests | `<command>` | <n> passed, <n> failed / skipped |
| Secrets | search | <n> found |
| TODOs | search | <n> found |
| README | file check | ok / missing / incomplete |
| Size | line counts | <n> issues |
```

Severity headings with no findings are written with the line `None.` under them.

The score calculation comes before the `**Score:**` line on purpose: the model must do the arithmetic before it commits to a number. With the score line first, SDK runs wrote a guessed score (51) and then a different result in the calculation (46). See `COMPARISON.md`.

### `shared/prompt.py`

`SYSTEM_PROMPT` is one string built from sections 4, 5 and this section, in this order:

1. Role: "You are CodeHealth, an agent that audits a code project and writes a health report. You only read files and run allowed commands. You never modify, create or delete files, and never install anything."
2. The four phases and the detection rules (section 4), including the detection table as a compact list.
3. The six checks, severities and score rules (section 5).
4. The report template above, and: "Your final message must be only the report, in exactly this format."
5. Working rules: "Paths in tool calls are relative to the project root. Skip these folders: \<IGNORED\_DIRS>. Read large files in parts. Be efficient: do not read the same file twice. Base every finding on something you actually saw; never guess. The Score line must equal the result of the Score calculation line."

`build_task(engine: str, project_name: str) -> str` returns the user message: `"Audit the project in the current working directory. Project folder name: <project_name>. Engine name for the report: <engine>."` Each engine passes `project_path.name`, so the report title can name the folder (the tools only see relative paths).

Both engines import `SYSTEM_PROMPT` and `build_task` from here and do not add any other instructions.

## 7. Variant 1: LangGraph (`api_agent/`)

Everything the SDK gives for free is written here by hand: the tools, the agent loop and the safety checks. The graph is built explicitly (not with `create_react_agent`) so the loop stays visible.

### `api_agent/tools.py`

One factory, `make_tools(root: Path, on_event) -> list`, returns four `@tool` functions that close over `root` and `on_event`. Every tool calls `on_event` once with its description, and every path argument goes through `shared.safety.resolve_inside(root, path)`. A path outside the root returns the text `BLOCKED: path is outside the project` to the model instead of raising.

| Tool | Arguments | Behavior | Limits |
| --- | --- | --- | --- |
| `list_files` | `path: str = "."` | Recursive listing, one line per file: `src/app.py (120 lines)`, or `(binary)` when the first 1024 bytes contain a null byte. Skips `IGNORED_DIRS` | 500 entries, then `... truncated` |
| `read_file` | `path: str, start_line: int = 1, max_lines: int = 300` | Header `path (lines a–b of N)`, then numbered lines | `max_lines` capped at 300 |
| `search_code` | `pattern: str, file_glob: str = "*"` | Case-insensitive Python regex over text files matching the glob, skipping `IGNORED_DIRS`. Lines as `file:line: text`, each cut to 200 characters | 100 matches. Invalid regex returns `ERROR: invalid regex` |
| `run_command` | `command: str` | Runs `shared.safety.check_command(command)`; if blocked, returns `BLOCKED: <reason>` and calls `on_event("Blocked: ...")`. Otherwise `shlex.split`, resolve the executable with `shutil.which` (so `npm.cmd` works on Windows), then `subprocess.run(args, cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, shell=False)` (explicit UTF-8, because Windows would otherwise decode with the system code page and can crash on non-English output). Returns `exit code <n>` plus the last 4000 characters of stdout + stderr | Timeout returns `TIMEOUT after 180s`. Executable not found returns `command not found: <name>` |

### `api_agent/agent.py`

```python
llm = ChatAnthropic(model=MODEL, max_tokens=8192).bind_tools(tools)

def agent_node(state: MessagesState):
    return {"messages": [llm.invoke([SystemMessage(SYSTEM_PROMPT)] + state["messages"])]}

graph = StateGraph(MessagesState)
graph.add_node("agent", agent_node)
graph.add_node("tools", ToolNode(tools))
graph.add_edge(START, "agent")
graph.add_conditional_edges("agent", tools_condition)   # tool calls -> "tools", else END
graph.add_edge("tools", "agent")
```

`run()` builds the tools and the graph, then calls `graph.invoke({"messages": [HumanMessage(build_task("langgraph", project_path.name))]}, {"recursion_limit": 2 * MAX_TURNS + 1})` and times the call.

- **Report:** the text content of the last `AIMessage`.
- **Tokens:** sum `usage_metadata["input_tokens"]` and `["output_tokens"]` over all `AIMessage`s. Cached input tokens: sum `usage_metadata["input_token_details"]["cache_read"]` when present, else 0.
- **Tool calls:** the number of `ToolMessage`s. **Cost:** `None`.
- **Turn limit:** catch `GraphRecursionError` and raise `RuntimeError("Agent stopped: turn limit reached")`. The CLI prints it in red and exits with code 1.

## 8. Variant 2: Claude Agent SDK (`sdk_agent/`)

The SDK provides the tools (`Read`, `Glob`, `Grep`, `Bash`) and the agent loop. This variant only configures them and adds two `PreToolUse` hooks that apply the same safety policy as variant 1. Everything lives in one file, `sdk_agent/agent.py`. It requires `claude-agent-sdk>=0.2.177` (needed for `on_failure="block"`).

### Options

```python
options = ClaudeAgentOptions(
    system_prompt=SYSTEM_PROMPT,
    model=MODEL,
    cwd=str(project_path),
    max_turns=MAX_TURNS,
    allowed_tools=["Read", "Glob", "Grep", "Bash"],          # auto-approved
    disallowed_tools=["Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch", "Agent",
                      "PowerShell"],   # Claude Code's Windows shell tool, not covered by the hooks
    permission_mode="dontAsk",     # anything not pre-approved is denied, never prompted
    setting_sources=[],            # do not load the checked project's .claude/ settings or CLAUDE.md
    hooks={"PreToolUse": [
        HookMatcher(matcher="Bash", hooks=[guard_bash], on_failure="block"),
        HookMatcher(matcher="Read|Glob|Grep", hooks=[guard_paths], on_failure="block"),
    ]},
)
```

### Hooks

Both hooks are `async def hook(input_data, tool_use_id, context)` closures defined inside `run()`, so they can call `on_event`.

- **`guard_bash`:** passes `input_data["tool_input"]["command"]` to `shared.safety.check_command`. Allowed returns `{}`. Blocked calls `on_event("Blocked: <command> (<reason>)")` and returns `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": <reason>}}`.
- **`guard_paths`:** takes `tool_input.get("file_path")` or `tool_input.get("path")`. If present, checks it with `shared.safety.resolve_inside(project_path, value)` and denies the same way when it is outside the project.

### `run()`

An inner `async def _run()` iterates `query(prompt=build_task("sdk", project_path.name), options=options)`; `run()` calls `asyncio.run(_run())` and times it.

- **`AssistantMessage`:** for each `ToolUseBlock`, add 1 to the tool-call count and call `on_event` with `Read <path relative to project>`, `Glob <pattern>`, `Grep <pattern>` or `Bash: <command>`.
- **`ResultMessage`:** if `subtype != "success"`, raise `RuntimeError(f"Agent stopped: {subtype}")`. Otherwise report = `result`, input tokens = `usage["input_tokens"] + usage.get("cache_creation_input_tokens", 0) + usage.get("cache_read_input_tokens", 0)`, cached input tokens = `usage["cache_read_input_tokens"]`, output tokens = `usage["output_tokens"]`, cost = `total_cost_usd`.

## 9. Safety (`shared/safety.py`)

One policy, used by both engines: the agent may read files inside the project and run a fixed list of read-only build, test and version commands. Nothing else.

### `check_command(command: str) -> tuple[bool, str]`

Returns `(True, "")` or `(False, reason)`. A command is allowed only if all of these hold:

1. It contains none of these characters or sequences: `;` `&` `|` `>` `<` `` ` `` `$(` `\n`. This blocks chaining, pipes, redirects and substitution.
2. After `strip()` and collapsing repeated spaces, it equals one of the allowed commands, or starts with one followed by a space.
3. No argument is an absolute path (starts with `/`, `\` or a drive letter such as `C:`), and no argument has a path part (split on `/` and `\`) that is exactly `..`. So `../x` is blocked, while Go's `./...` is allowed.

Allowed commands:

```text
python --version          python -m compileall -q .     python -m pytest -q
node --version            npm run build                 npm test
dotnet --version          dotnet build                  dotnet test
mvn -v                    mvn -q compile                mvn -q test
gradle --version          gradle build -x test          gradle test
go version                go build ./...                go test ./...
cargo --version           cargo build                   cargo test
git log                   git status
```

The reason strings are short and specific: `contains a forbidden character: |`, `not in allowlist`, `path outside project: ../x`.

### `resolve_inside(root: Path, path: str) -> Path`

Resolves `path` against `root` (absolute paths are resolved as given) and returns it if it is `root` or inside it. Otherwise it raises `ValueError("path is outside the project")`.

### `tests/test_safety.py`

At least these cases: `python -m pytest -q` allowed; `npm test` allowed; `npm install` blocked; `rm -rf .` blocked; `dotnet build; rm x` blocked; `cat x | sh` blocked; `python -m pytest -q ../other` blocked; `resolve_inside` accepts `src/a.py` and rejects `../secret.txt` and an absolute path outside the root.

### Known limit (goes in the README)

Build and test commands execute the project's own code and scripts (for example `npm test` runs whatever `package.json` says). Run CodeHealth only on projects you trust.

## 10. The sick project (`examples/sick-project/`)

A tiny Python inventory module with five planted problems and one healthy check. Because the problems are known in advance, both engines can be scored against an answer key. It needs only `pytest`, so it runs anywhere Python does.

```text
examples/sick-project/
├── requirements.txt        # pytest
├── inventory/
│   ├── __init__.py         # empty
│   ├── config.py           # planted secrets
│   └── service.py          # planted bug, TODOs, long function
└── tests/
    └── test_service.py     # 3 tests, 1 fails
```

There is deliberately **no README**.

### Contents

- **`inventory/config.py`:** `DB_HOST = "localhost"`, `DB_PASSWORD = "SuperSecret123!"`, `API_KEY = "demo-9f8a7c6b5e4d3c2b1a0f"`. The values are fake and do not match any real provider's key format, so GitHub push protection will not flag them.
- **`inventory/service.py`:**
  - `calculate_total(items: list[dict]) -> float`: sum of `price * quantity`. Correct. Above it: `# TODO: handle negative quantities`.
  - `apply_discount(price: float, percent: float) -> float`: **planted bug**, returns `price - percent` instead of `price * (1 - percent / 100)`. Above it: `# FIXME: rounding is wrong for some currencies`.
  - `generate_inventory_report(items: list[dict]) -> str`: a working but **75–85 line** function that builds a text report with repetitive inline formatting (header, one block per item, low-stock warnings, totals) instead of helpers.
- **`tests/test_service.py`:** `test_calculate_total` (passes), `test_apply_discount` with `apply_discount(200, 10) == 180` (fails: the bug returns 190), `test_report_has_header` (passes).

Running `python -m pytest -q` inside the folder gives 2 passed, 1 failed. `python -m compileall -q .` succeeds.

### `examples/EXPECTED_FINDINGS.md` (the answer key)

Kept outside `sick-project/` so the agent never reads it.

| # | Planted problem | Expected severity | Deduction |
| --- | --- | --- | --- |
| 1 | Secrets in `inventory/config.py` | Critical | −25 |
| 2 | `test_apply_discount` fails, cause: `apply_discount` subtracts instead of multiplying | High | −15 |
| 3 | No README | Medium | −8 |
| 4 | `generate_inventory_report` is over 60 lines | Low | −3 |
| 5 | 2 TODO/FIXME comments in `service.py` | Low | −3 |
| – | Build passes (must NOT be reported as a problem) | – | 0 |

Expected score: **46/100 (D)**. A finding counts as found only if it names the right file and, for #2, the real cause in `apply_discount`.

## 11. Comparison method (`COMPARISON.md`)

Each engine runs **3 times** on `examples/sick-project`, and `COMPARISON.md` records the averages plus a short qualitative section. Running more than once matters because model output varies from run to run.

| Metric | How it is measured | LangGraph | SDK |
| --- | --- | --- | --- |
| Agent code size | Non-blank, non-comment lines in `api_agent/` vs `sdk_agent/` (excluding `__init__.py`) |  |  |
| Agent files | Number of `.py` files with code |  |  |
| Planted problems found | Out of 5, by the rules of section 10 |  |  |
| False positives | Reported problems that are not real |  |  |
| Score given | vs. expected 46 |  |  |
| Duration | Seconds, from the CLI summary |  |  |
| Input / output tokens | From the CLI summary |  |  |
| Cached input tokens | Cache reads, from the CLI summary (included in input tokens) |  |  |
| Tool calls | From the CLI summary |  |  |
| Cost | USD (SDK only) | – |  |
| Blocked commands | Count of `Blocked:` lines |  |  |

Under the table, `COMPARISON.md` has three short headings: **What the SDK gave for free**, **What LangGraph made me understand**, **When I would choose each**. Leah writes these; Claude Code leaves them as empty headings.

## 12. Out of scope

Do not build any of these unless a later instruction asks for them:

- A `compare` command that runs both engines automatically (planned bonus after stage 4).
- Fixing problems, editing files, or installing dependencies in the checked project.
- Web search, subagents, MCP servers, memory between runs.
- LangSmith tracing, retries, streaming of model text, config files, CLI options beyond section 2.
- Docker, CI, packaging for PyPI.

## 13. Build plan: 4 stages

Each stage ends with acceptance checks. Claude Code stops after each stage and waits for approval.

### Stage 1 – Foundation

Build: `pyproject.toml`, `.env.example`, `.gitignore`, all of `shared/`, `cli/main.py`, `tests/test_safety.py`, `examples/sick-project/` and `examples/EXPECTED_FINDINGS.md`. The engine folders do not exist yet; the CLI prints `Engine '<name>' is not implemented yet` (exit 1) when its module cannot be imported.

Acceptance:

- [ ] `pip install -e ".[dev]"` works and `codehealth --help` shows the usage of section 2.
- [ ] `codehealth ./does-not-exist` prints the red error line and exits with code 2.
- [ ] `python -m pytest tests` passes.
- [ ] Inside `examples/sick-project`, `python -m pytest -q` gives 2 passed, 1 failed.

### Stage 2 – Variant 1: LangGraph

Build: `api_agent/tools.py` and `api_agent/agent.py` (section 7).

Acceptance:

- [ ] `codehealth examples/sick-project --engine langgraph` prints one progress line per tool call and the summary panel, and saves `HEALTH_REPORT_langgraph.md` in the format of section 6.
- [ ] The report finds at least 4 of the 5 planted problems and does not report the build as failing.
- [ ] Nothing was written inside `examples/sick-project` (check with `git status`).

### Stage 3 – Variant 2: Claude Agent SDK

Build: `sdk_agent/agent.py` (section 8).

Acceptance:

- [ ] `codehealth examples/sick-project --engine sdk` gives the same kind of output and saves `HEALTH_REPORT_sdk.md`.
- [ ] At least 4 of 5 planted problems found; build not reported as failing.
- [ ] Hook test: temporarily set `build_task` to also ask for `npm install`, run once, confirm a `Blocked:` line appears and nothing was installed, then revert the change.
- [ ] Nothing was written inside `examples/sick-project`.

### Stage 4 – README and comparison

Build:

- `COMPARISON.md`: the table of section 11 with the code-size and file-count rows filled in by Claude Code. Leah fills in the run results and the three reflection headings herself.
- `README.md`, in this order: one-paragraph description; a sample of the terminal output; install and setup; usage; how it works (the four phases); the architecture (the folder tree of section 3 and the `run()` contract); the two variants side by side in a short table of what each one had to build by hand; safety and the known limit (section 9); the sick project and the answer key; a link to `COMPARISON.md`.

Acceptance:

- [ ] Following the README from a fresh clone gets a working `codehealth` run.
- [ ] `codehealth` on a folder with no marker files gives a report with stack `unknown`, an Info finding, and the static checks only.
