---
name: verify
description: The pre-commit and pre-submit check for AutoBI Assistant - offline tests, demo data, a fresh-clone check, and (only with the user's OK) the paid live steps - onboarding, one question and the golden-set eval with its pass rate, cost and latency. Use before any commit of agent code, before running bootcamp-submit, and whenever asked whether the work is complete. Reports results plainly and never weakens a failing check.
---

# verify

Run from the project root. Stop at the first failing step and report it.

## Free steps (always)

```bash
poetry check --lock                                    # pyproject.toml and poetry.lock agree
poetry run python -m compileall -q autobi evals        # syntax
poetry run pytest -q                                   # offline tests, no API calls
poetry run python -m autobi demo                       # demo sources rebuild from the seed
poetry run python -m autobi sources                    # the workspace in sources.toml loads
```

## Paid steps (only after the user says yes, each time)

These call the model on the user's key. Before running them, tell the user what will run and roughly
what it costs, then wait for an explicit OK. This skill listing them is not permission.

```bash
poetry run python -m autobi onboard                                    # ~ $0.25, writes data/profile.md
poetry run python -m autobi ask "Which industry brings in the most revenue?"   # ~ $0.05
poetry run python -m evals.run_evals --skip-onboard                    # 13 cases, ~ $0.50
```

## Scope
- Quick pre-commit on a code change: the free steps.
- Prompt, model, effort or tool-description change: the free steps, then ask for the eval and
  compare its summary with the last file in `evals/results/`. A case that passed before and fails now
  is a regression; report it by id.
- Before `bootcamp-submit`: the free steps, the fresh-clone check below, and the paid steps if the
  user agrees.

## Fresh-clone check (before submitting)
The evaluator runs the project from its own copy, without `.venv`, `traces/`, `data/demo/`,
`data/profile.md` or anything gitignored, with `.env` copied in. Check the free part of that:

```bash
tmp=$(mktemp -d) && rsync -a --exclude .venv --exclude traces --exclude data/demo --exclude data/profile.md \
  --exclude .local --exclude .env --exclude __pycache__ ./ "$tmp"/ && cd "$tmp" && poetry install -q \
  && poetry run pytest -q && poetry run python -m autobi sources
```

A live question in the fresh copy (with `.env` copied in) is a paid step: ask first.

## Reporting
One line per step: pass, or the first error. For evals: `passed/total`, the failing ids with their
detail line, average cost and latency, onboarding cost, and the results file. Never edit a golden case,
loosen a checker or raise the step limit just to make a failing case pass; that is the "evals that
cannot fail" trap.
