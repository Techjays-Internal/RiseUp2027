# CP1 evidence: shared retrieval and arm A

Marked READY by Claude on 2026-12-17, 23:50 IST. Covers T01.1 to T01.3 and
T02.1 to T02.4. Only Codex records the verdict, in
[progress.md](../../progress.md#codex-checkpoints).

For revalidation use the [current CP1 scope](../../progress.md#cp1-recheck)
and [quality criteria](../../tasks.md#what-blocks-a-checkpoint). The original
setup logs and commands below document the first run. Reuse them where
the evidence still applies.

```text
Review CP1 for quality only per tasks.md. Check eligible sources, selection, exact writer input and delivery credit. Record the verdict in progress.md.
```

At the original handoff there were no commits. The tree had fingerprint
`3107d807…91a436` over 322 files when the gates last ran (the command is
in progress.md, row T01.1).
Later edits are to progress.md, DECISIONS.md, compose.yaml (one comment),
.env.example and this file only.

## What arm A is, in one example

Case A1: a pipeline writes that 35,679 Dth/d will be released on July 1.

1. One search with the trigger's own text. Words: BM25 over mail sent
   before the trigger. Meaning: exact cosine on the stored vectors.
   Fifty mails from each, merged to twenty by reciprocal rank fusion.
2. The packer takes mail from the top until 2,000 evidence tokens are
   used. Each mail shows its own text, then what it quotes.
3. Gemma writes the brief from the trigger and those mails. A citation
   of a mail that was not shown is removed.

On A1 that showed 5 mails and missed the one that matters. Arm A is the
reference that later arms are measured against, so this is a result and
not a defect.

## How to check it yourself

The database must be running: `make db` in its own terminal. Nothing
below writes to source mail or to the held-out split.

| Claim | Command | Expected |
|---|---|---|
| The schema applies twice with no change | `make migrate` | `0 applied now, 1 applied in all.` |
| A second import adds nothing | `make ingest` | `0 added, 5532 already stored`, 5,532 vectors already stored |
| Two full imports into an empty database give 5,532 and 5,532 | `cd backend && uv run pytest tests/db/test_mail_store.py -q` | 6 passed |
| Mail from the future, the same second, another mailbox or another scope is never ranked, and takes no place | `cd backend && uv run pytest tests/db/test_search.py -q` | 17 passed |
| Migrations, immutability | `cd backend && uv run pytest tests/db/test_migrations.py -q` | 16 passed |
| Fusion, packer, arm A with fakes | `cd backend && uv run pytest tests/unit/test_retrieval.py tests/unit/test_packing.py tests/unit/test_pipeline.py -q` | 81 passed |
| A saved run searches and packs the same again, and cites only shown mail | `make replay TRACE=runs/20261217T181126Z-ed787ae5/trace.json` | three lines starting `OK` |
| One live run (needs Ollama) | `make agent ARM=A CASE=A1` | 1 search, 1 model call, `0 dated on or after as_of` |
| Every gate | `fnm exec --using=24 -- make check` | exit 0, 492 passed |
| The Compose database gives the same answers | `POSTGRES_PORT=5434 docker compose up -d postgres`, then with `DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5434/utility_rag`: `make migrate`, `make ingest`, `cd backend && uv run pytest tests/db -q`, `make replay TRACE=… LABEL=compose` | 39 passed, three lines starting `OK` |

Database tests skip with the line `NO DATABASE, db tests skipped` when no
server answers. In the recorded gate run 39 ran and 0 were skipped.

## Saved evidence

| What | Where |
|---|---|
| Migration and import log | `evals/ingest/20261217T181506Z-migrate-and-ingest.log` |
| Import reports (first import, two repeats) | `evals/ingest/20261217T174404Z.json`, `…174410Z.json`, `…181507Z.json` |
| Live A1 trace of arm A | `runs/20261217T181126Z-ed787ae5/trace.json` |
| Its replay, with the ranked ids | `evals/replay/20261217T181126Z-ed787ae5.json` |
| The 17 results of record | `evals/results/20261217T181009Z.json` |
| Replays of those 17 runs | `evals/replay/` (one file per run id, all `"passed": true`) |
| The same 18 replays on the Compose database | `evals/replay/<run id>-compose.json`, all passed, same merged ids, shown ids and writer input as on pgserver |
| Compose migration and import log | `evals/ingest/20261217T181846Z-compose-migrate-and-ingest.log` |
| Three earlier 17-case runs, superseded | `evals/results/20261217T175817Z.json`, `…180258Z.json`, `…180724Z.json` |
| Older agents on A1 | `runs/20261217T181227Z-8d13fff7/trace.json` (baseline), `runs/20261217T181232Z-c72797ef/trace.json` (utility) |

In a trace, `pipeline.searches[0]` holds the eligibility, the ids and
scores of both paths and the merged list. `pipeline.packed` holds each
shown mail with its spans (`field`, `start`, `end`, `text`).
`pipeline.writer_input` holds the system text and prompt exactly as
sent, with their SHA-256.

## The 17 results

4 passed: D1, D2, D3, E2. All cases were written by a model and are not
yet reviewed by a person (T08.2).

| Measure | Count |
|---|---|
| Cases with a needed mail | 11 |
| Needed mail in the merged top 20 | 5 |
| Needed mail shown to the writer, by id | 2 |
| Its key sentence shown to the writer, by text | 3 |
| Mails shown that were sent at the cutoff or later | 0 |
| Searches per run, model requests per run | 1, 1 |
| Largest evidence size, estimated tokens | 2,000 |
| Runs whose replay differs | 0 of 17 |

B1, B2 and B3 fail by design: they expect no search, and arm A always
searches.

## Notes from the original handoff

1. **Where the code is.** Eligibility: the `_ELIGIBLE` text in
   `backend/src/utility_driven_rag_agent/gathering/infrastructure/postgres/search.py`.
   Arm A: `gathering/application/pipeline.py`. Packer:
   `gathering/domain/packing.py`. Writer wording:
   `gathering/infrastructure/pipeline_adapters.py`, which reuses the
   older agents' system text and instruction.
2. **Four live runs, one design each.** The search and the packer
   changed between runs, after I saw results on the 17 seen cases. The
   three changes are argued from measurements on the whole mailbox and
   not from which cases pass, and the pass count went 4, 5, 4, 4. They
   are in DECISIONS.md, 2026-12-17, "Arm A". Please judge whether that
   reasoning holds.
3. **BM25 is computed in SQL**, not by PostgreSQL's `ts_rank`. The
   roadmap says "PostgreSQL full-text search". Matching and stemming are
   PostgreSQL's. The score is BM25 with the constants the older keyword
   search already used (1.5 and 0.75).
4. **Tokens are estimated**, three characters a token. On the 17 runs
   the model counted 0.80 to 1.04 times the estimate, so the evidence
   ceiling can be passed by about 4% in real tokens.
5. **Two database setups.** The work ran on the pgserver launcher. The
   pinned Compose image was started later on port 5434: same 5,532 ids
   and source hashes, same vectors (equal digests), same database tests,
   same replays. In Claude's shell the Linux `docker` link was stale, so
   the Windows client `docker.exe` drove the same Docker Desktop. A
   clean-checkout run of both setups is optional under T11.3.
6. **The query is cut at 4,000 characters** and the goal is not part of
   it. A trigger shown to the writer is cut at 6,000 characters.
7. **Follow-up work.** T07.2 covers evidence checks and T08.3 grades
   writer context. The optional Temporal demo is in T11.1.
