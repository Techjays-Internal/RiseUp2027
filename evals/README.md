# Luna evals

A simple pass/fail eval runner. Luna suggests, the geometry code checks. Every check here is plain Python
(`geometry.verify`, file reads, comparisons). No model grades a run.

| File | What it is |
|---|---|
| `cases.json` | The eval cases (schema in `docs/DESIGN.md` §10). |
| `solver.py` | A brute-force search for fixes. It is the ground truth for "a fix exists" or "no fix exists". |
| `run_evals.py` | The runner: runs each case, checks it, writes the results files. |
| `results/` | One `.json` and one `.md` file per eval run. |

## How to run

```bash
uv run python evals/run_evals.py                                  # every case, LangGraph agent (mode graph)
uv run python evals/run_evals.py --mode raw                       # the hand-written loop instead
uv run python evals/run_evals.py --cases E01,E03                  # only some cases
uv run python evals/run_evals.py --mode oracle                    # harness self-test, no LLM (see below)
uv run python evals/run_evals.py --cases-file /tmp/my_cases.json  # another cases file
uv run python evals/run_evals.py --workers 3 --max-steps 12       # parallel cases; agent step budget
```

- `--workers` (default 3) is how many cases run at once, in a thread pool. Lower it if subAPI returns 429 (busy).
- `--max-steps` is passed to `run_agent`. By default the agent uses `LUNA_MAX_STEPS` from `.env`.
  It is separate from each case's `expect.max_steps`, which is a check (see 5 below).
- `--results-dir` changes where the results files go (the tests use it).
- The exit code is 0 when every case passes, 1 when any case fails, and 2 when the cases file cannot be read.

Live modes (`graph`, `raw`) call `luna.runner.run_agent(scene, request, mode=..., echo=False)` and need subAPI
running, as set in `.env`. Unit tests for the checks need neither:

```bash
uv run pytest -q tests/test_evals_runner.py
```

## The checks

Each check is pass/fail with a reason. A check that does not apply to a case is skipped.
**A case passes only if every check that applies passes.**

| # | Check | Applies when | Passes when |
|---|---|---|---|
| 0 | `no_error` | always | The run finished without an error. A run that crashes is a failed case, with the error as the reason. It never stops the other cases. |
| 1 | `verdict` | always | The verdict equals `expect.verdict` (`fixed`, `no_verified_fix` or `needs_clarification`). |
| 2a | `clash_id` | Luna said `fixed` and `expect.clash_id` is set | Luna fixed the expected clash. |
| 2b | `options_verify` | Luna said `fixed` | Every option re-verifies: the runner loads the scene fresh from disk, finds the clash's pair with `geometry.clash_by_id`, and runs `geometry.verify` on each option's edits. One failing option fails the check. `fixed` with no options also fails. |
| 3 | `must_not_edit` | `expect.must_not_edit` is not empty | No option has a `move` or `resize` whose `element` is in the list. An `opening` does not count as editing its host beam: cutting a web opening is how a beam is left in place. |
| 4 | `expect_op` | `expect.expect_op` is set | At least one option uses that op (for example `opening`). |
| 5 | `max_steps` | `expect.max_steps` is set | The run's `steps` ≤ `expect.max_steps`. |
| 6 | `trace` | always | `runs/<run_id>.jsonl` exists and has a `run_start`, at least one `model_call` with a non-null `input_tokens`, and a `run_end`. |

Option re-verification (2b) does not trust the agent's `verified: true` flag or the tool's own check. It verifies again
against the scene file.

To add a check, write `check_<name>(case, run) -> Check | None` in `run_evals.py` (return `None` when it does not
apply) and append it to `CHECKS`.

## Where the expected answers come from

The `expect.verdict` of every case comes from `solver.py`, a brute-force search over moves, resizes and web openings
that keeps only fixes `geometry.verify` accepts. If the solver finds a verified fix, the case expects `fixed`. If it
finds none, the case expects `no_verified_fix`. **The ground truth never comes from a model.**
`needs_clarification` cases are ambiguous requests (for example "fix the duct clash" when two ducts clash). A human
writes those.

## Oracle mode: testing the harness without an LLM

```bash
uv run python evals/run_evals.py --mode oracle
```

Oracle mode replaces the agent with the solver, so the whole pipeline runs offline, in seconds, at no token cost.
For each case it:

1. picks the clash: `expect.clash_id`, or the scene's only clash if the case does not set one;
2. calls `solver.solve(scene, clash_id, max_options=3)` and submits the result through the real `submit_options`
   tool: `fixed` with those options if there are any, `no_verified_fix` if there are none;
3. **shortcut:** if the case expects `needs_clarification`, the oracle just asks a question. It does not read the
   request, so these cases pass by construction in oracle mode;
4. writes a small fake trace under `runs/` (a `run_start`, one `model_call` with `input_tokens: 0`, the
   `submit_options` tool call and a `run_end`), so check 6 runs as normal.

What a result in oracle mode means:

- **All pass:** the runner, the checks, the solver and `cases.json` agree with each other.
- **A `verdict` failure:** the case's `expect.verdict` disagrees with the solver. Fix the case or the solver.
- **An `options_verify` failure:** the solver returned a fix that `geometry.verify` rejects. That is a solver bug.
- **An `expect_op` or `must_not_edit` failure:** the solver's first three options do not show the expected kind of fix.
  Check whether the expectation is too strict.

Oracle mode tests the harness, not Luna. Its token and latency numbers are zero by design.

## Reading the results

Each run writes two files to `evals/results/`, named `<YYYYmmdd-HHMMSS>-<mode>`:

- **`.md`**: a table with one row per case. Columns: case, scene, expected → got verdict, failed checks, steps,
  tokens in/out, latency in seconds, PASS/FAIL. After the table come the totals (pass rate, total tokens,
  total and mean latency per case, wall-clock time, mean steps) and a list of every failed check with its reason.
- **`.json`**: all the details. The top level holds the mode, model, settings and `summary` (the same totals).
  `cases[]` has, for each case: the case itself, `passed`, `failed` (check names), `checks` (name, ok, reason),
  steps, tokens, latency, `run_id`, `trace_path`, `stopped_reason`, `error`, `traceback` (if the run crashed) and
  Luna's full `submission`.

To find out why a case failed, read the reason in the `.md`, then open the case's `trace_path` to see each model
call and tool call step by step.

Total latency adds up the latency of each case. The cases run in parallel, so the wall-clock time is shorter.

## Week 2 additions

- **32 cases** (E01–E32). Each case has a `tag` naming the failure it baits (`prompt_injection`, `loop_bait`, `give_up_bait`, `bad_arguments`, `hallucination_bait`, `budget`, `multi_storey`, `baseline`); `tests/test_golden_set.py` checks every expectation against the solver.
- **Per case:** `tokens`, `cost_usd`, `latency_s`, `steps`, `stop_reason` and `failure_category` (rules in `classify_failure`).
- **Summary:** pass rate, mean/median/p95 latency, mean and total cost, mean tokens and steps, and a failures-by-category table.
- `--compare OLD.json` prints before/after per category; `--compare OLD.json --against NEW.json` compares two saved runs with no model calls.
- Write-up of what failed and what changed: [FAILURES.md](FAILURES.md).
