# Coding Standards

Code is written test-first with the `tdd` skill; see `.claude/standards/testing.md`.

## General

| Setting | Value |
|---------|-------|
| Python | 3.11+ |
| Dependencies | Poetry: `poetry add` (dev tools: `--group dev`); commit `pyproject.toml` and `poetry.lock` together |
| Indentation | 4 spaces |
| Line length | 110 characters |
| Quotes | Double quotes |
| Trailing commas | Yes, in multi-line structures |

Naming: `PascalCase` classes, `snake_case` functions and variables, `UPPER_SNAKE_CASE` constants,
`_leading_underscore` for private. Type hints on every function signature (`list[str]`, `X | None`).
Imports: standard library, then third-party, then local (`from . import ...`).

## Project rules

- **One place calls the model:** `autobi/llm.py`. Calls go through the official `anthropic` SDK,
  never an OpenAI-compatible shim. The model, effort and step limit come from `.env` with defaults
  in `llm.py`; nothing else reads those variables.
- **Keys only in `.env`.** Never in code, tests, traces, docs or the decision log. `.env` is
  gitignored and never submitted.
- **Current Claude API shapes:** `tool_choice` `auto` (Opus / Sonnet 5.5 reject forced tool choice),
  no `temperature`, effort in `output_config`, assistant content appended back unchanged.
- **Tools never raise to the loop.** A failure the model can fix becomes `sources.ToolError` with a message
  that says what to do next, sent back as an `is_error` tool result.
- **Read-only sources.** SQL sources open read-only (SQLite `mode=ro`, a read-only session elsewhere);
  DuckDB has external access off and locked; the single-SELECT check is a further layer, not the only one.
- **Business-agnostic.** No domain knowledge in prompts or code; it comes from the user's notes and the
  onboarding profile.
- **Every run is traced.** A new step type (guard, retry, budget stop) gets its own trace entry with
  latency; model calls record tokens. Traces go to `traces/`, which is gitignored.
- **Synthetic data only.** No customer or client data, names or secrets anywhere in the repo.

## Error handling

Catch specific exceptions (`anthropic.RateLimitError`, `sqlalchemy.exc.SQLAlchemyError`, `duckdb.Error`, `sources.ToolError`), most specific
first. No bare `except:`. The eval runner is the one place that catches `Exception`, so a crashing
case is recorded as a failure rather than stopping the run.
