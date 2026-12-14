# CP1 recheck: evidence for revalidation

Marked READY by Claude on 2026-12-18, 00:51 IST. It answers the
[CP1 recheck scope](../../progress.md#cp1-recheck) under the
[quality criteria](../../tasks.md#what-blocks-a-checkpoint). The first
bundle, [CP1.md](CP1.md), and the first verdict stay as they were. Only
Codex records the verdict, in [progress.md](../../progress.md#codex-checkpoints).

The code under review is commit `01b7516` on `main` (the first review
was of `7c41dad`). `git diff 7c41dad 01b7516 --stat` lists what changed.
Traces live in `runs/`, which git ignores, so review in this working
tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP1 for quality only per tasks.md. Check eligible sources, selection, exact writer input and delivery credit. Record the verdict in progress.md.
```

## The short answer

- **No score moved.** The fixes change what a *stopped* run is credited
  with. No run of the 17 development cases was stopped. With the fixed
  code, all 18 saved traces replay to the same search lists, the same
  spans and the same writer input, and a fresh live run gives the same
  writer input for all 17 cases. The result of record stays 4 of 17
  passed, with the needed sentence shown in 3 of the 11 cases that need
  evidence.
- **A stopped run now earns nothing.** Before, a run whose writer was
  refused by a ceiling was still credited with the mail it had packed.
  Now mail counts as shown only when a writer call was made with it.
- **A stopped run keeps its row.** Before, a run with no search ended
  the whole case set with an `IndexError`. Now it is a row with its stop
  reason, and the next case runs.

## What to check, per task

### T02.1: the stored mail and vectors are the mailbox

Run `make ingest-check` (reads only, embeds 40 mails again with the
model). Saved: [ingest check](../ingest/20261217T191318Z-check.json).

| Check | Result |
|---|---|
| Every mail of the file is stored once under `germany-c` / `owner` with its source hash, and nothing else is stored | 5,532 of 5,532, 0 under another owner |
| One vector per mail, 768 numbers, made from the mail's present text | 5,532 of 5,532 |
| Each stored vector is the cached vector of the same mail | 5,532 compared, largest difference 9.7e-09 |
| 40 mails embedded again: closest stored vector is the mail's own | 40 of 40, lowest cosine to own 0.999986 |

`make ingest` again with the fixed code: 0 added, 5,532 already stored,
0 vectors replaced ([report](../ingest/20261217T191212Z.json)).
Eligibility did not change: the 17 search tests in
`backend/tests/db/test_search.py` pass, and all saved traces replay.

The two import defects of the first review are fixed too, with tests,
though the recheck scope no longer asks for it. An id stored under
another mailbox or scope is refused before any write, and a cache that
lists an id twice is not used.

### T02.3: what the writer really received

The run record now keeps two things apart
(`backend/src/utility_driven_rag_agent/gathering/domain/arms.py`):

- `proposed_input`: the prompt as composed from the packed mail.
- `writer_input`: what a writer call was made with. Empty when the
  writer was never called.

Shown ids, shown sentences, delivered tokens and the ids a brief may
cite all come from the second one only.

Focused checks:

- `cd backend && uv run pytest tests/unit/test_pipeline.py tests/unit/test_evaluation.py tests/unit/test_packing.py`:
  33 + 8 + 63 passed. Fake search and model, real service, pipeline,
  packer and prompt wording. A context refusal and a time refusal each
  give zero shown ids, zero shown groups, zero shown sentences and zero
  delivered tokens, while the packed ids stay on record.
- `make early-stops` (real database, real mail, live model for the
  first way only). Saved: [early-stops.json](early-stops.json).

| Way arm A was run on C2 and E2 | Stop | Needed mail shown | Its sentence shown |
|---|---|---|---|
| Common limits | finished | 1 of 1, both cases | 1 of 1, both cases |
| Context too small for the writer (1,600 tokens) | budget, writer not called | 0 of 1 | 0 of 1 |
| No search allowed | budget, no search, writer not called | 0 of 1 | 0 of 1 |

The first review showed, with fakes, that the second way was credited
and that the third way crashed. The tests named below repeat that on
the old behaviour.

The packer now prices the whole block, header lines included, before it
takes a mail. A mail with no text can no longer be added to a spent
budget (it took 26 tokens at an allowance of 0). No mail of the 17
cases was affected: every saved pack replays unchanged.

### T02.4: the 17 cases and their traces

Run `make reconcile RESULTS=evals/results/20261217T181009Z.json`. It
builds every row again from its saved trace with the present code, with
no model, and compares. Saved:
[run of record](../reconcile/20261217T181009Z.json),
[fresh run](../reconcile/20261217T191508Z.json).

| | Run of record | Fresh live run, fixed code |
|---|---|---|
| Results file | [20261217T181009Z](../results/20261217T181009Z.json) | [20261217T191508Z](../results/20261217T191508Z.json) |
| Rows for the 17 cases | 17, none crashed | 17, none crashed |
| Passed | 4 (D1, D2, D3, E2) | 4 (the same four) |
| Stopped early, writer not called | 0, 0 | 0, 0 |
| Of 11 cases needing evidence: needed mail in the merged top 20 | 5 | 5 |
| ... needed mail shown to the writer | 2 | 2 |
| ... needed sentence shown to the writer | 3 | 3 |
| Rows that differ from their trace | 0 | 0 |

- Same writer input (sha256) in both runs for 17 of 17 cases.
- Replay with the fixed code: 18 of 18 saved traces match
  (`evals/replay/*-cp1-recheck.json`), and 19 of 19 fresh traces match
  (the 17 above, plus A1 and H1 through `make agent`).
- `make agent ARM=A CASE=H1` now runs (it ended with exit code 2). Its
  writer input is the eval runner's for H1. Both older agents run every
  one of the 17 cases: `tests/unit/test_agent_cli.py`, 12 passed.

## Each first finding, and the test that fails without its fix

Each fix was undone in turn and the named tests failed. Then it was
put back.

| First finding | Fix | Tests that catch the old behaviour |
|---|---|---|
| Same id under a second mailbox changed a stored vector | Refused before any write. The vector write also checks the owner | `test_ingestion` (2), `tests/db/test_mail_store` (2) |
| Cache with an id listed twice was used | Cache refused, vectors made again with the model | `test_ingestion` (1), `test_vector_cache` (1), `test_mail_store` (1) |
| Unsent prompt credited as shown | `proposed_input` apart from `writer_input` | `test_pipeline` (4), `test_evaluation` (3) |
| Empty mail packed past the budget | Whole block priced first | `test_packing` (8) |
| Embedding time counted twice | Search charge holds database time only | `test_pipeline` (1) |
| Run without a search ended the set | Rows built in `application/evaluation.py`, every search read | `test_evaluation` (1), `test_pipeline` (1) |
| Only five case ids resolved in `make agent` | One loader for the CLI and the eval runner | `test_agent_cli` (9) |

## Gates

`fnm exec --using=24 -- make check`, exit 0: ruff format and lint,
pyright 0 errors, import-linter 5 kept, **605 passed** with no skips
(PostgreSQL 16.2 with pgvector 0.6.2 through `make db`), client
regenerated with no change, Biome, `tsc`, `vite build`.

## Not in this recheck

- The Compose database was not run again. The recheck scope lets a
  second setup wait.
- Work for CP2 (claim tables, the 500-mail snapshot) is in the same
  commit, unfinished, and is not offered for review here.
- Held-out cases stayed sealed.
