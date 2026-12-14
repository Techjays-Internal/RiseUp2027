# CP2: evidence for review

Marked READY by Claude on 2026-12-18, 01:05 IST. Covers T03.1 to T03.4,
T04.1, T04.2 and T05.1 to T05.3. Review under the
[quality criteria](../../tasks.md#what-blocks-a-checkpoint). Only Codex
records the verdict, in [progress.md](../../progress.md#codex-checkpoints).

The code under review is commit `ac94480` on `main`, not pushed. Traces and
the compile store are in folders git ignores, so review in this
working tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP2 for quality only per tasks.md. Check recall, support, provenance, corrections, conflicts and leakage. Record the verdict in progress.md.
```

## What this checkpoint is about

Mail is compiled into **claims**: short stated facts, each with the
exact words of the mail it comes from. A **snapshot** is one whole
compiled memory, written once. When a trigger arrives, the claims that
match it and still hold at that moment are cut to a **slice** that fits
the evidence allowance. Arm B will hand that slice to arm A's writer.

CP2 asks whether that memory can be trusted as evidence: are the claims
there, are they supported, do they point at their source, do later
corrections count only once they were sent, and does nothing leak from
the future.

## Two things to know first

1. **The pilot's labels are Claude's, not the owner's.** The owner
   declined review ("I'm not going to review anything"). T03.2 and T03.4
   stay unticked for that reason. Everything below that rests on the
   pilot is provisional.
2. **The snapshot is 500 mails, chosen to hold the case mail.** What
   memory finds in it says nothing yet about the full mailbox.

## Run these

All read only. The first needs the database (`make db`) and the
embedding model. The second needs nothing running.

| Command | What it shows |
|---|---|
| `make snapshot-check` | 14 checks on the frozen snapshot. Saved: [dev-500-check](../snapshots/dev-500-check-20261217T192654Z.json) |
| `make compile-check` | 500 mails stored, 0 failed, 1,286 of 1,286 claims with valid references, 0 duplicate ids, 0 mails out of date |
| `cd backend && uv run pytest tests/unit/test_memory.py tests/unit/test_snapshots.py tests/unit/test_subsets.py tests/unit/test_extraction.py tests/unit/test_compilation.py tests/db/test_memory_store.py` | 49 + 15 + 7 + 37 + 17 + 30 passed |

## The snapshot

| | |
|---|---|
| Manifest | [evals/snapshots/dev-500.json](../snapshots/dev-500.json) |
| Id and digest | `ms-9fae0eedbf19abe6`, sha256 `9fae0eed…6087a565` over mailbox, compiler version, mails, claims and aliases |
| Mailbox, scope, compiler | `germany-c`, `owner`, `gemma-claims-4` on `ollama:gemma4-e4b-8k` |
| Mails | 500 of 5,532. Plan: [dev-500.plan.json](../snapshots/dev-500.plan.json), ids sha256 `ea2bf10f…43bd3962` |
| How the 500 were chosen, in this order | 44 mails the 17 development cases name, 92 more from their threads, 124 from the A1/E1 history (contract 125008, Boston Gas, KeySpan), 101 already compiled for the pilot and the benchmark, 139 spread over lengths and thread sizes with seed 20261218 |
| Claims | 1,286: 972 state facts, 234 requests, 59 commitments, 21 decisions. 40 mails hold none |
| Links | 4 "replaces" and 1 "withdraws", from 15 claims the model marked as a change. 4 of the 15 had earlier claims to choose from. 0 open |
| Copy | `data/memory/snapshots/ms-9fae0eedbf19abe6.json` (git ignores `data/memory/`) |

## What was checked, by review question

### Provenance

- In SQL, over the whole snapshot: 1,286 of 1,286 source spans are the
  exact text of their stored mail at the stored position, 500 of 500
  mails carry the hash of the stored mail, and every claim is dated as
  the mail it comes from.
- The database refuses a source outside its snapshot, and refuses any
  UPDATE, DELETE or TRUNCATE on the six memory tables.

### Corrections and conflicts

- Tests on fixtures (`tests/db/test_memory_store.py`): a correction
  changes what holds and the old version stays stored. A cancellation
  counts only once it was observed. Two amounts for one contract both
  stay in the slice.
- On real mail, Claude read all five links of the snapshot.
  - Four are right. They are the Dominion payment of June 2002, which is
    development case C1: the later "do not pay" replaces three earlier
    requests and withdraws the earlier approval. Arm A failed C1 by
    citing that approval as current.
  - One is debatable. A 2002 claim on contract 125008 replaces a 2000
    claim on the same contract and volume. The newer claim restates the
    contract and the 35,465 volume and adds the term, so little is
    lost, but the older claim was not wrong.
- Not measured: how many real corrections the compiler did *not* mark.
  11 of the 15 marked changes had no earlier claim to choose from.

### Leakage

For each of the 17 development cases, at its cutoff:

- Search held to the snapshot returned no mail outside it, none from
  the cutoff on, and never the trigger (850 hits by words, 850 by
  meaning). The same searches not held did return 1,081 mails outside,
  so the hold is what keeps them out.
- Every slice came from snapshot mail sent before the cutoff.
- A memory cut off at the cutoff, loaded into an empty database, gave
  the same eligible claims and the same slice as the whole snapshot,
  for 17 of 17 cases. 769 later mails and 1,614 later claims were in
  play across the cases.
- A1 and E1, one trigger with two goals, get the same slice: 36
  entries, 1,942 tokens.

### Recall and support

- Pilot, 20 mails, attempt 4 of 4 (all four attempts are in
  progress.md): critical facts 17 of 19 (89%), supported claims 50 of
  51 (98%), references 51 of 51, leaks 0. **Provisional**: labels and
  the support reading are Claude's, and the prompt was revised three
  times against these same 20 mails.
- A first look at what memory could deliver, from the snapshot check.
  Of the 11 development cases that need evidence, the slice holds a
  claim from a needed mail in **9** (not A2, not H4). Arm A showed the
  needed mail in 2 of 11 on the full mailbox. This is not yet a fair
  comparison: the snapshot is small and holds the case mail by
  construction, "a claim from the needed mail" is not "the needed
  sentence", and no writer has read a slice yet. T05.4 measures it.

## Compiling the 500

| Run | Read | Result |
|---|---|---|
| Pilot and benchmark (earlier) | 120 mails | 120 completed |
| [First run of the plan](../compilation/20261217T184505Z-dev-500.json) | 380 new, 120 reused | 376 completed, **4 failed**, 1,180.8 s, 3.14 s per completed mail |
| [Second run](../compilation/20261217T192524Z-dev-500-rerun.json) | the 4, 496 reused | 4 completed, 0 failed |

The four failures had one cause: the model's answer reached its 1,500
token limit before it was finished. The compiler now asks once more
with room for 3,000 tokens when an answer was cut off, as far as the
question leaves room in the model's context. The question and the
checks are the same, so a mail answered within the first length is
read as before and the compiler version stays `gemma-claims-4`. On the
second run two of the four fitted in the first length after all, and
two needed the longer one (1,576 and 1,508 tokens).

## Two defects found and fixed while building this

- The rule that leaves a repeat out of a slice also ran when earlier
  claims were offered to the linker. An older claim in the same words
  as a newer one was then not offered, and could stay current after a
  correction. Offering now uses the matching rule without the repeat
  rule. The snapshot was linked again under the fixed rule: no offered
  list changed.
- The two databases sort text differently (`C` and `en_US.utf8`), so
  ids came back in two orders. Ids are now ordered with `COLLATE "C"`,
  which is Python's order.

## Gates

`fnm exec --using=24 -- make check`, exit 0: ruff, pyright 0 errors,
import-linter 5 kept, **619 passed** with no skips, client regenerated
unchanged, frontend built.

## Not done here

- The snapshot was not loaded and checked on the Compose database this
  time. An earlier run of `tests/db` there passed (69 tests) before the
  later changes. The recheck scope lets a second setup wait.
- The full mailbox is not compiled. That is T04.3 and needs CP2 PASS.
- Held-out cases stayed sealed.
