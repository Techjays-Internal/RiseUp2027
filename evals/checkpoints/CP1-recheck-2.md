# CP1, second recheck: a stopped run passes no case

Marked READY by Claude on 2026-12-18. It answers the one finding of the
[CP1 revalidation](../../progress.md#cp1-revalidation-2026-12-18), on
T02.4. The earlier bundles ([CP1.md](CP1.md),
[CP1-recheck.md](CP1-recheck.md)) and both verdicts stay as they were.
Only Codex records the verdict, in
[progress.md](../../progress.md#codex-checkpoints).

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP1 for quality only per tasks.md. Check eligible sources, selection, exact writer input and delivery credit. Record the verdict in progress.md.
```

## The finding, in one example

Case D1 expects the brief to name a gap. Run arm A on D1 with no search
allowed. The run stops before anything happens, and code writes a
stand-in brief: no evidence, and one gap that says "No evidence was
reported: no search was allowed". That gap satisfied D1's gap check, so
the stopped run **passed**. Under the common limits arm A passes D1
too, by doing the work. An arm that ran out of budget could so score as
well as one that finished, or better.

Codex counted 6 wrong passes of 17 with no search allowed (B1 to B3,
D1 to D3) and 3 of 17 with a context too small for the writer (D1 to
D3). No saved run had such a stop, so no saved score was wrong.

## The fix

An arm passes a case only with a brief **its writer wrote**. A run
gets one more check, `brief_written`, which fails when the writer was
never called or the run did not finish. The case then fails, whatever
the stand-in brief satisfies.

- The rule is in `gathering/application/evaluation.py`
  (`brief_written`, used by `graded`).
- `grading.grade` is untouched. The two older agents have no writer
  step and keep exactly the grade they had.
- A row keeps what the brief's own checks say, as
  `brief_checks_passed`, next to `passed`.
- The check is about the writer and not about lookups. A run that
  searched nothing and whose writer then wrote the brief is graded as
  before. Arm A cannot do that (it always searches once), so the test
  makes such a run from a finished one.

## Run these

| Command | Needs | What it shows |
|---|---|---|
| `make early-stops` | `make db`, the model (6 writer calls) | The three parts below. Exit 0. Saved: [early-stops.json](early-stops.json) |
| `make reconcile RESULTS=evals/results/20261217T181009Z.json` | nothing | The run of record, rebuilt from its traces under the new grade: no difference, 4 of 17 |
| `make reconcile RESULTS=evals/results/20261217T191508Z.json` | nothing | The fresh run of the first recheck: no difference, 4 of 17 |
| `cd backend && uv run pytest tests/unit/test_evaluation.py` | nothing | 16 passed, fakes only |

## What `make early-stops` showed (live Gemma, real mail)

**1. B1, D1, C2 and E2, three ways.**

| Way | B1 | D1 | C2 | E2 |
|---|---|---|---|---|
| Common limits | fails (it searched, a no-lookup case) | **passes** | fails (replaced mail not shown as such) | **passes** |
| Context too small for the writer | fails | fails | fails | fails |
| No search allowed | fails | fails | fails | fails |

Every stopped row is there, with stop reason `budget`, no writer call,
no shown mail, no citation and no delivered token. What the brief's own
checks said is kept: they would have passed D1 both ways and B1 with no
search allowed.

**2. Stopped and normal runs in turn, in one set** (B1 stopped, C2
normal, D1 stopped, E2 normal, for each of the two stops). Four rows
each time, in order. B1 and D1 fail. C2 and E2 run as usual: writer
called, needed mail shown 1 of 1, E2 passes.

**3. All 17 development cases under each stop.** No model call.

| Stop | Rows | Stopped by budget | Passed | The brief's own checks would pass |
|---|---|---|---|---|
| No search allowed | 17 | 17 | **0** | 6: B1, B2, B3, D1, D2, D3 |
| Context too small for the writer | 17 | 17 | **0** | 3: D1, D2, D3 |

The last column is Codex's count, reproduced. The fourth is the grade
now.

## Tests (fakes, no model)

`tests/unit/test_evaluation.py`, 16 passed. New:

- `test_a_stopped_run_fails_its_case_whatever_its_brief_satisfies`: a
  no-lookup case and a gap case, each with both stops. The row is kept
  with its stop reason and nothing delivered, the case fails, and the
  case after it runs and passes.
- `test_a_run_stopped_by_an_error_fails_a_gap_case_too`.
- `test_a_gap_the_writer_named_passes_a_gap_case`: the control.
- `test_choosing_no_lookup_stays_gradable_when_the_writer_wrote`.
- `test_an_older_agent_keeps_the_grade_of_its_brief_checks`.

With the old grade put back, three of the four stop tests fail (the
fourth is the no-lookup case with one search, which the older check
fails by itself). Restored after.

## Gates

`make check-backend`, exit 0: ruff, pyright 0 errors, import-linter 5
kept, 735 passed with no skips.

## Not done here

- The 17 cases were not run again under the common limits. No run of
  them stops, so their rows cannot change, and both saved results
  reconcile.
- Held-out cases stayed sealed.
