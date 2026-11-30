# CLAUDE.md

Guidance for Claude Code in this repository.

## Project

AutoBI Assistant: a business-agnostic BI agent. The user connects one or more data sources (SQL
databases, file folders; more kinds to come). The agent onboards them into a data profile and
answers business questions across all of them. It must never assume a particular business or
schema. Product requirements are in `docs/PRD.md`.

Built for the Rise Up 2027 Engineering bootcamp, one project across three weeks: week 1 frameworks,
week 2 harness, week 3 evals. The bootcamp rules, weekly plan and Friday submission are in the
`rise-up` skill.

## Commands

```bash
poetry install                                          # deps from pyproject.toml / poetry.lock into ./.venv
poetry add <pkg>  /  poetry add --group dev <pkg>       # add a dependency (never pip install into .venv)
cp .env.example .env                                    # the user adds ANTHROPIC_API_KEY
poetry run pytest -q                                    # offline tests (free)
poetry run python -m autobi demo                        # rebuild the synthetic demo sources (free)
poetry run python -m autobi sources                     # list connected sources (free)
poetry run python -m autobi onboard                     # PAID: explore sources, write data/profile.md
poetry run python -m autobi ask "..."                   # PAID: answer one question
poetry run python -m evals.run_evals [--skip-onboard] [--only id1,id2]   # PAID: golden set
```

On this machine `poetry` lives under pyenv's Python 3.12.3; if the `poetry` shim says "command not found",
use `~/.pyenv/versions/3.12.3/bin/poetry` (or `pyenv shell 3.12.3` first).

## Architecture

| File | Role |
|---|---|
| `autobi/sources.py` | `SqlSource` (SQLAlchemy URL), `FileSource` (folder into DuckDB), `Workspace` (shared DuckDB, `scratch.*` results, config, eval oracle) |
| `autobi/tools.py` | Strict tool schemas and the dispatcher; tool errors return as `is_error` results |
| `autobi/graph.py` | LangGraph loop (`model` and `tools` nodes, step limit) in `onboard` and `ask` modes |
| `autobi/llm.py` | The only Claude call (official `anthropic` SDK), both system prompts, settings from `.env` |
| `autobi/trace.py` | Per-run trace (model calls, tool calls, tokens, latency, cost) to `traces/<run_id>.json` |
| `autobi/demo.py` | Seeded synthetic demo sources in `data/demo/` (gitignored, rebuilt on first use) |
| `sources.toml` | The workspace: sources, user notes, profile path |
| `evals/` | `golden.jsonl` (expected values from `expected_sql` over every source) and `run_evals.py` |
| `README.md`, `DECISIONS.md`, `docs/PRD.md` | What the evaluator reads first; keep them current |

## Rules

- **Never run anything that calls the model without the user's explicit OK, every time.** That
  covers `autobi onboard`, `autobi ask`, `evals.run_evals` and live smoke tests. Say what will run
  and roughly what it costs, then wait. A skill that lists a live step is not permission.
- The product is business-agnostic. No domain knowledge in prompts or code. Domain facts belong in
  the user's notes or the discovered profile, and the demo business only in `demo.py` and the
  golden set.
- Synthetic data only. No customer or client data, names or secrets anywhere.
- Keys only in `.env`. Never read `.env`; ask the user to edit it.
- Every design choice gets a dated entry in `DECISIONS.md`. The README covers problem, setup, run and
  evals.
- Code changes are test-first (`tdd` skill). Behaviour changes are eval-first and compared with the
  last run in `evals/results/` (`.claude/standards/testing.md`), with the user's OK for the paid run.
- Run the `verify` skill before a commit and before submitting.
- Never run `bootcamp-submit` (submit or rescore) yourself: one submission a week, final. Prepare and
  verify; the user submits.
- `.local/` holds bootcamp material and the archived week 1 prototype. It's never submitted; don't
  copy from it into the repo.

Standards: `.claude/standards/coding.md`, `testing.md`, `git.md`.
