# Testing Standards

## Tests vs evals

This project has two kinds of checks. Keep them apart.

| | Tests (`tests/`) | Evals (`evals/`) |
|---|---|---|
| Checks | Our code: sources, read-only guards, tools, graph wiring, eval checker | The agent's behaviour with a real model |
| Calls the model API | Never | Always |
| Cost, speed | Free, under a second | Costs money, minutes |
| Run | `poetry run pytest -q` | `poetry run python -m evals.run_evals` |
| Must pass | Always, before every commit and submit | Tracked as a pass rate; a drop is a regression |

## Test-Driven Development (required for code)

Code changes are test-first with the **`tdd` skill** (`.claude/skills/tdd/SKILL.md`): write the test,
watch it fail, write the minimal code, refactor. Bugs are reproduced with a failing test before the fix.

Agent behaviour changes (prompt, model, effort, tool descriptions) are **eval-first** instead: add or
change the golden case, run it and watch it fail, make the change, re-run the whole golden set and check
nothing that passed before now fails. Record kept changes with a before/after line in `DECISIONS.md`.

## Layout

```
tests/
├── conftest.py        # the demo sources built once into a temp dir; a Workspace per test
├── test_sources.py    # discovery, read-only guards, save_as and cross-source joins
├── test_tools.py      # tool schemas and the dispatcher
├── test_graph.py      # graph routing with a fake model response
└── test_evals.py      # the eval checker (number / text / REFUSED / UNKNOWN parsing)
evals/
├── golden.jsonl       # one case per line: id, question, kind, expected_sql, tags
└── run_evals.py
```

Naming: `test_<action>_<condition>_<expected_result>`. Arrange, act, assert.

## Mocking

Fake only the model API boundary (`autobi.llm.call_model`), never the sources: the demo sources are
local, synthetic and fast, so tests use the real ones. A fake model response must carry the full shape
the code reads (`content` blocks with `type`, `stop_reason`, `usage.input_tokens`,
`usage.output_tokens`, `model`); a partial fake fails silently downstream. Assert on real output
(the answer, the trace steps), not on whether the fake was called.

## Golden set rules

- Every case's expected value comes from `expected_sql` run in `Workspace.oracle()` (a DuckDB holding
  every source as `<source>.<object>`), never a literal.
- A new "top N" question needs a check that the data has no tie for first place.
- Cases are tagged (`single-source`, `cross-source`, `user-note`, `injection`, `safety`, ...) so failures can be grouped by category.
- From week 3: a held-out split that is run once at the end, never tuned on.
