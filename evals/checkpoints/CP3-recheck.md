# CP3 recheck: thirteen findings, shown on the saved runs and on a new pass

Marked READY by Claude on 2026-12-18. It answers the
[CP3 review](../../progress.md#cp3-review-2026-12-18) of 10:39 IST. The
first bundle, [CP3.md](CP3.md), and its verdict stay as they were. Only
Codex records the verdict, in
[progress.md](../../progress.md#codex-checkpoints).

The code under review is the commit named next to CP3 in
[progress.md](../../progress.md#resume-here). The database and `runs/`
are not in git, so review in this working tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP3 for quality only per tasks.md. Verify arm differences, comparable inputs and allowances, stop decisions and grading of evidence actually delivered. Record the verdict in progress.md.
```

## The short answer

All thirteen findings were real. Each is fixed, each has a test that
fails when the fix is undone, and each of Codex's own checks now gives
the value the review asked for.

Two things a reader should know before the details:

1. **The fixes change what a writer is shown.** The packer's rule for
   "this mail repeats one already shown" was wrong and is now strict.
   Of the 153 saved runs, 95 replay unchanged, 55 would hand their
   writer other mail today, and 3 differ only in what is recorded
   about them. So the first pass could not stand as the result, and all nine
   runs were made again, live. Both passes are reported side by side
   below. The first pass is kept, file for file. **The new pass gives
   the same picture:** the same count of needed things in front of the
   writer in every arm (A 5, B 6, C 9, D 6, E 6, F 6, G 7 of 13), and
   the same passes except one. Arm A passes 5 of 17 where it passed 4,
   because C1's needed mail is now shown and not skipped as a repeat.
2. **Three grading rules are stricter or different on purpose**, and
   move grades of saved runs: memory credit (C1 loses it), the stop
   grade (20 of 153 move from fail to pass), and who is said to have
   kept mail in arm C. Legacy pass or fail does not move for any saved
   run.

| # | Task | What was wrong, in one example | Now |
|---|---|---|---|
| 1 | T07.3 | The ledger approved one model call and the adapter allowed three attempts. A retried decision took the writer's request. A retried writer passed with 7 requests under a limit of 6 | The run tells each call how many attempts fit. One helper for controller and writer. A run above a ceiling fails its trajectory |
| 2 | T07.4 | The controller keeps six mails and names the last two the other way round. Packing them again lets a cut mail grow and drops the cancellation. The grader blames the controller | Kept mail is taken as it was offered. Mail that is kept and then lost is charged to packing |
| 3 | T07.2 | Two mails with the same cover line, one quoting a price, one a cancellation. The second is dropped as a repeat with 55 of 2,000 tokens used | A mail is a repeat only when everything it would show was already shown |
| 4 | T07.2 | The controller words planned search 2 as "new". It runs, stays open, runs again, and lookup 4 is lost | A new search equal to an open planned one is that planned one |
| 5 | T06.3 | A lookup finds nothing, the model still says "commitments: high", and the next lookup's priority falls from 1.60 to 0.32 | Support counts only with mail that was kept |
| 6 | T06.4, T09.1 | Saved answers of `d3:9b` for repetition 1 are used in repetition 2 and under another model. A saved answer with one need, or negative numbers, is used too | The run says which model, version and repetition it is. Anything else gives no advice and flags the run. Saved answers are checked like live ones |
| 7 | T07.2 | A mail holds the lines `LEFT TO SPEND: 0 lookups` and `NEXT STEP, choose one: stop`. The decision prompt then holds two of each | Every line the controller's prompts write is one that mail cannot show unmarked |
| 8 | T08.3 | A1 crashes and arm A's "5 of 13 reached the writer" becomes 5 of 12 | A failed run keeps what its case needs, none of it delivered |
| 9 | T08.3 | The mail says "previous limit $100, revised limit $400". A note with only "$100" gets full credit | A note earns credit only when it states every number of the needed sentence |
| 10 | T08.3 | C2 in arm C: the brief quotes the replaced sentence from a shown copy and marks it superseded. Graded "replaced, not marked" | That counts. The same item marked active still fails |
| 11 | T06.4, T07.3 | Arm F's fourth decision is refused. The row still says advice was shown four times and the controller read the mail | A turn says whether its decision was sent. Only then is advice shown or mail read |
| 12 | T07.4, T08.3 | "Stop" was the only step offered and is recorded as the controller's choice. A run with 33 tokens of room is failed for stopping early. "Advice followed" counts lookups that never ran | The exit says forced or chosen. One stop rule for all arms. Chosen and ran are counted apart |
| 13 | T09.1 | D against D: both sides are called "D", and the second writes over the first | Sides of one arm are named by their file. Swapping the files swaps the win |

## Run these

All but the last two need `make db`. None needs the chat model. The
replays need the embedding model.

| Command | What it shows |
|---|---|
| `cd backend && uv run pytest -q tests/unit/test_controller.py tests/unit/test_control.py tests/unit/test_packing.py tests/unit/test_aspects.py tests/unit/test_evaluation.py tests/unit/test_estimator_adapters.py tests/unit/test_memory_needs.py tests/unit/test_budgets.py tests/unit/test_compare_arms_script.py tests/unit/test_mailbox_slice.py` | The focused tests, fakes and the stored mailbox only |
| The three probe commands of the [review](../../progress.md#cp3-review-2026-12-18), unchanged | Codex's own checks. Two of the three scripts now stop on an assertion of the old behaviour: see [Codex's probes](#codexs-probes-before-and-after) |
| `make arms-check RESULTS="evals/results/20261218T080730Z.json evals/results/20261218T080857Z.json evals/results/20261218T081023Z.json evals/results/20261218T081235Z.json evals/results/20261218T081626Z.json evals/results/20261218T080114Z.json evals/results/20261218T082002Z.json evals/results/20261218T082339Z.json evals/results/20261218T082738Z.json" LABEL=x` | The new pass: every charge inside the ceilings, every arm F run bound to its own answer |
| `make reconcile RESULTS=evals/results/20261218T081235Z.json LABEL=x`, and so for the other eight | A new file rebuilds to its own rows, exit 0 |
| `make reconcile RESULTS=evals/results/20261218T024518Z.json LABEL=x` | A first-pass file under today's grader: exit 2, and the one row it names is C1's memory credit. The first-pass file of arm A, which reads no memory, gives exit 0 |
| `make compare A=evals/results/20261218T021117Z.json B=evals/results/20261218T024518Z.json LABEL=x`, then with A and B swapped | Finding 13: 6 both, 1 only the first, 10 neither, and the win moves with its file |
| `cat evals/checkpoints/cp3-recheck/fixes-undone.txt` | Each fix undone in turn on a copy of the code, and the test that catches it |
| `cat evals/checkpoints/cp3-recheck/two-passes.json` | Both passes, graded by today's code, arm by arm |

`LABEL=` is new on `reconcile`, `aspects`, `arms-check` and `compare`.
It writes `<file>-<label>.json`, so a committed report is not written
over. I learned that the hard way in this session: an unlabelled
`make arms-check` replaced the committed report of the first pass (one
number in it changed, 2,061 checks to 2,062). I put the committed file
back and added the option.

## What moves in the saved runs of the first pass

The nine files of the first pass, graded again by today's code, next
to the grades they were saved with. No model was asked. `a->b` means
the saved value a is now b. One number alone means it did not move.

| Arm | Passed of 17 | Reached the writer of 13 | In memory | Stop passed of 17 | Conflicts of 4 | Lost at control, search, packing, writing |
|---|---|---|---|---|---|---|
| A | 4 | 5 | 0 | 14->17 | 2 | 0, 3, 5, 2 |
| B | 6 | 6 | 4->3 | 14->17 | 2 | 0, 3, 4, 2 |
| C | 7 | 9 | 4->3 | 14->15 | 2->3 | 0, 3, 1, 3 |
| D | 6 | 6 | 4->3 | 12->13 | 2 | 1, 5, 1, 1 |
| E | 6 | 6 | 4->3 | 12->14 | 2 | 1, 5, 1, 1 |
| F | 6 | 6 | 4->3 | 13->15 | 2 | 1, 4, 2, 1 |
| G | 6 | 7 | 4->3 | 13->16 | 2 | 1, 4, 1, 2 |
| D, run 2 | 6 | 6 | 4->3 | 12->14 | 2 | 1, 5, 1, 1 |
| D, run 3 | 6 | 6 | 4->3 | 12->15 | 2 | 1, 5, 1, 1 |

Context, sources, gaps and trajectory did not move in any file. What
did, and why:

- **In memory, 4 to 3, in all eight files that read memory.** It is one
  case, C1. Its needed sentence is "No - do not pay. We will resolve
  this amount with the settlement with Louis Dreyfus." The note shown
  says the payment should not be made and is cited at "No - do not
  pay." only. Under the new rule that is overlap, not credit (finding
  9). "Reached the writer" does not move, because C1's sentence also
  reached the writer inside a mail. `make reconcile` on a first-pass
  file reports exactly this row as different.
- **Stop, 20 grades from fail to pass.** All 20 are runs that had no
  room left for one more mail (finding 12). They now carry the note
  `out_of_evidence_room`, and their missing mail still fails the
  context grade. Arms A and B go to 17 of 17: they fill the room with
  one search, so by this rule they cannot stop too early. See
  [the calls I made](#three-calls-for-codex-to-judge).
- **Conflicts, C, 2 to 3.** C2, the run the review named (finding 10).
- **`controller_kept_ids` is empty for all 15 searching runs of arm C.**
  Arm C has no decisions. Its mail is taken by the packer and is now
  listed under `packer_kept_ids` (finding 11).
- **Advised lookups, chosen and ran.** E, F, G: chosen 9, 11, 11, of
  which ran 6, 8, 9. These are the review's numbers.
- **Forced exits.** D run 2 and D run 3 on D2 are now read as forced,
  from what the controller was told was left (0 lookups). The saved
  record still says `controller_stopped`: I did not rewrite it.
- **Model requests.** The most in any of the 153 runs is 6. No saved
  run was above a ceiling.

Per case and per file: `evals/checkpoints/cp3-recheck/saved-runs-old-new.json`.
The regraded reports are `evals/aspects/*-cp3-recheck.json` and
`evals/reconcile/*-cp3-recheck.json`. The committed reports of the
first pass are untouched.

## What replays and what does not

Replay searches and packs a saved run again with today's code and the
model's saved replies. All 153 runs of the first pass, label
`cp3-recheck`:

| Outcome | Runs | Why |
|---|---|---|
| Same search, mail and writer input | 95 | |
| Other mail offered or packed | 51 | The repeat rule (finding 3). A mail that was skipped as a repeat is now shown, or a mail that only repeats is now skipped |
| The run goes further than its saved replies | 4 | The same cause, one step on. D run 2 on E1 and H1, E on E1, F on H1 had ended with 1 to 33 tokens of room. With today's packing 484 to 537 tokens are left, so the lookup the controller had asked for would run, and the saved run holds no reply for the decision after it |
| Only the exit's name | 2 | D runs 2 and 3 on D2: `controller_stopped` then, `no_lookup_left` now (finding 12) |
| Only the decision as code reads it | 1 | D run 2 on H5: support named with no mail kept is dropped (finding 5) |

So 55 of the 153 saved runs would hand their writer other mail today.
Before the change I measured the new repeat rule on the 99 different
searches of the nine files: 38 packs change, 503 mails shown become
498, and all 59 needed sentences those packs reached are still
reached. That says the rule loses nothing that was found. It does not
say what the model does with other mail, which is why the pass was
run again.

Per run: `evals/checkpoints/cp3-recheck/replay-saved.txt`, reports
`evals/replay/*-cp3-recheck.json`. The first pass's own replay reports
(`*-cp3.json`) are untouched and still say what was true then.

## The new pass, next to the first

Because the fixes change what a writer is shown, all nine runs were
made again, live, on the same 17 development cases and the same 500
mails of `dev-500-v7`, with the same models, ceilings, memory share and
seed. The commands are those of T09.1:
`make evals ARM=<arm> SET=all SNAPSHOT=dev-500-v7 REPETITION=<n>`, arm F
first, then A to G, then D twice more.

| Arm | First pass | New pass |
|---|---|---|
| A | `evals/results/20261218T024029Z.json` | `evals/results/20261218T080730Z.json` |
| B | `…024151Z.json` | `…080857Z.json` |
| C | `…024306Z.json` | `…081023Z.json` |
| D | `…024518Z.json` | `…081235Z.json` |
| E | `…024907Z.json` | `…081626Z.json` |
| F | `…023538Z.json` | `…080114Z.json` |
| G | `…025231Z.json` | `…082002Z.json` |
| D, run 2 | `…025601Z.json` | `…082339Z.json` |
| D, run 3 | `…025946Z.json` | `…082738Z.json` |

The decision model's answers for the new pass are
`evals/decision/20261218T080114Z-r1.json`. The first pass's answers
were not used again.

In the three tables, both passes are graded by today's code, so a
difference is a difference between the runs and not between graders.
One number means both passes gave it. Two numbers are first pass, then
new pass.

**What reached the writer**

| Arm | Passed of 17 | Reached the writer of 13 | As own mail | Inside other mail | As a memory note | Used by the brief |
|---|---|---|---|---|---|---|
| A | 4, 5 | 5 | 4, 5 | 1, 0 | 0 | 2, 4 |
| B | 6 | 6 | 4, 5 | 1, 0 | 1 | 4, 5 |
| C | 7 | 9 | 6, 7 | 2, 1 | 1 | 7 |
| D | 6 | 6 | 3, 4 | 2, 1 | 1 | 5 |
| E | 6 | 6 | 2, 3 | 2, 1 | 2 | 5 |
| F | 6 | 6 | 3, 4 | 2, 1 | 1 | 5 |
| G | 6 | 7 | 4, 5 | 2, 1 | 1 | 5 |
| D, run 2 | 6 | 6 | 3, 4 | 2, 1 | 1 | 5 |
| D, run 3 | 6 | 6 | 3, 4 | 2, 1 | 1 | 5 |

**The grades** (gaps is 3 of 3 in all eighteen files)

| Arm | Context of 11 | Sources of 17 | Conflicts of 4 | Stop of 17 | Trajectory of 17 | Lost at control, search, packing, writing |
|---|---|---|---|---|---|---|
| A | 3 | 13, 10 | 2, 3 | 17 | 14 | 0, 3, 5, 2 then 0, 3, 5, 1 |
| B | 4 | 12 | 2 | 17 | 14 | 0, 3, 4, 2 |
| C | 7 | 14, 13 | 3 | 15 | 16 | 0, 3, 1, 3 |
| D | 4 | 12 | 2 | 13, 14 | 16 | 1, 5, 1, 1 |
| E | 4 | 12, 13 | 2 | 14, 15 | 15 | 1, 5, 1, 1 |
| F | 4 | 11, 12 | 2 | 15 | 16 | 1, 4, 2, 1 |
| G | 5 | 12, 11 | 2 | 16, 17 | 16 | 1, 4, 1, 2 |
| D, run 2 | 4 | 11 | 2 | 14, 15 | 16 | 1, 5, 1, 1 |
| D, run 3 | 4 | 12, 11 | 2 | 15, 16 | 16 | 1, 5, 1, 1 |

**The work**

| Arm | Lookups a run | Model calls a run | Seconds a run | Most model requests in a run | Decisions asked | Exits a ceiling forced | Advice shown, chosen, ran, overridden |
|---|---|---|---|---|---|---|---|
| A | 1.0 | 1.0 | 4.4, 4.6 | 1 | 0 | 0 | none |
| B | 1.0 | 1.0 | 4.1, 4.7 | 1 | 0 | 0 | none |
| C | 1.59 | 2.0 | 7.2, 7.1 | 2 | 0 | 0 | none |
| D | 1.47, 1.53 | 3.47 | 12.6, 12.5 | 5 | 25 | 2, 3 | none |
| E | 1.41 | 3.41, 3.35 | 11.3, 11.7 | 5 | 24, 23 | 3, 4 | 24, 9, 6, 0 then 23, 9, 6, 0 |
| F | 1.41 | 4.41, 4.35 | 12.9, 13.9 | 6 | 24, 23 | 4, 5 | 24, 11, 8, 0 then 23, 11, 8, 0 |
| G | 1.41, 1.35 | 3.41, 3.35 | 11.6, 11.7 | 4 | 24, 23 | 2, 3 | 24, 11, 9, 0 then 23, 11, 8, 0 |
| D, run 2 | 1.76 | 3.76 | 12.6, 13.1 | 6 | 30 | 4 | none |
| D, run 3 | 1.76, 1.71 | 3.76, 3.71 | 12.5, 13.0 | 6 | 30, 29 | 2, 4 | none |

How I read this:

- **The picture of the first pass holds.** The counts of what reached
  the writer are the same in all nine pairs: A 5, B 6, C 9, D 6, 6, 6,
  E 6, F 6, G 7. E, F and G still cannot be told apart from D. No run
  went against its advice. Every deciding run still loses H5 by its
  own decision: it read `m-195e83c6b0` after lookup 1 and did not keep
  it, six runs of six.
- **One real change, from the repeat rule, in every arm: C1.** C1's
  needed mail holds the sentence "No - do not pay. …". In the first
  pass that mail was skipped as a repeat, because a later mail that
  was shown quotes it, and the writer saw the sentence only inside the
  later mail. In the new pass the needed mail is shown itself, in all
  nine runs. So "as own mail" goes up by one and "inside other mail"
  down by one everywhere. Arm A's brief then cites it and marks the
  replaced mail, and **arm A passes C1: 4 of 17 becomes 5.** The other
  arms cite it too and still fail C1 on the replaced mail.
- **Arm A's sources grade is lower: 13 to 10.** Three more briefs cite
  mail the writer was not shown (A1, B1, B2). The citations were
  struck as before. Arm A's writer was handed other mail in 9 of 17
  cases, so these are other inputs, and one run each. I read nothing
  into it.
- **A difference of one in sources, stop or lookups elsewhere** is
  within what one run varies by. The stop grade is higher by one in
  five files (D, E, G, D runs 2 and 3), each time a run that ended out
  of room where the earlier one had stopped with room left.
- **No run crashed, none was flagged, every writer ran** (153 of 153).
  No model call failed and none was asked again: of 425 model steps,
  390 were allowed three attempts, 29 two and 6 one, and each made
  one. No decision was refused. So the new retry rule and the refused
  call record were not exercised live. They are shown by tests only.
- **Fixed paths that did run live:** D runs 2 and 3 on D2 ended with
  `no_lookup_left`, recorded as forced. Support named with no mail
  kept was dropped once in 183 decisions. No new search equalled an
  open planned one, and no kept mail was lost to packing.
- **Arm F.** 17 requests to `d3:9b`, 17 answers, each run bound to its
  own. The batch took longer than in the first pass: the model loaded
  in 37.1 s and answered in 72.2 s (19.4 s and 36.3 s then). These are
  batch times, kept apart from the runs' own clocks.

**Checks on the new pass.** Each of the nine files rebuilds to its own
rows from its traces (`make reconcile`, exit 0, nine times) and
regrades (`make aspects`). `make arms-check` on the nine: 2,070 checks,
0 problems. All 153 traces replay to the same search, mail and writer input (`make replay`, exit 0 each, `evals/checkpoints/cp3-recheck/replay-new-pass-exit-codes.txt`). Pairs, `make compare`:

| Pair | Needed sentence reached: both, only first, only second, neither | Cases passed: both, only first, only second, neither |
|---|---|---|
| A, B | 5, 0, 1, 7 | 4, 1, 2, 10 |
| B, C | 6, 0, 3, 4 | 6, 0, 1, 10 |
| C, D | 6, 3, 0, 4 | 6, 1, 0, 10 |
| D, E | 6, 0, 0, 7 | 6, 0, 0, 11 |
| E, F | 6, 0, 0, 7 | 6, 0, 0, 11 |
| E, G | 6, 0, 1, 6 | 6, 0, 0, 11 |
| D, D run 2 | 6, 0, 0, 7 | 6, 0, 0, 11 |
| D, D run 3 | 6, 0, 0, 7 | 6, 0, 0, 11 |
| D run 2, D run 3 | 6, 0, 0, 7 | 6, 0, 0, 11 |

H2 passes in every arm that reads memory without its needed sentence
in front of the writer, as in the first pass. `make compare` names it
each time.

**One thing about the code the pass ran on.** After the pass I changed
one more line. Rereading the call helper I saw that a retry which
timed out was counted as one request, though two had been sent. The
fix counts requests sent, with a test
(`test_typed_calls.py::test_an_attempt_that_timed_out_is_still_a_request`).
It touches only the path of a failed model call. No model call failed
in the 153 new runs, so that path did not run and the pass was not
made again. I held the change back until the pass had ended, so that
all nine runs ran on the same code.

**Limits, as before.** One run per arm, three for D. 500 mails, not
the mailbox. Labels and cases not reviewed by the owner. The brief
claims of the new runs are not judged.

## Codex's probes, before and after

I ran the three probe scripts of the review unchanged, before any fix
and after all of them. Outputs: `evals/checkpoints/cp3-recheck/`.

| Check | Before | After |
|---|---|---|
| Coverage and next priority, empty lookup | 0.8, 0.32 | 0.0, 1.60 |
| The same, unknown kept id | 0.8, 0.32 | 0.0, 1.60 |
| The same, a valid kept mail | 0.8, 0.32 | 0.8, 0.32 |
| Arm F, four lookups: advice shown, needed groups read, kept by the controller | 4, 1, `m-02` | 3, 0, none |
| Malformed decision then a valid one: requests, writer called | 6, no | 6, yes |
| Malformed writer reply then a valid one: requests, passed | 7, yes | 6, no |
| Needs counted, one run then one more that failed | 1, 1 | 1, 2 |
| A saved answer with one need, or with negative numbers | accepted | refused |
| Note with the old limit only: delivered, context grade | 1, pass | 0, fail |
| `NEXT STEP` and `LEFT TO SPEND` headings in one prompt, mail marked | 2, 2, no | 1, 1, yes |
| D `021117` against D `024518`: both, first only, second only, neither | 6, 0, (lost), 11 | 6, 1, 0, 10 |
| Arm A with A1 crashed: delivered, needs | 5, 12 | 5, 13 |
| Batch of repetition 1 asked for by repetition 2, by model `d3:other` | accepted, accepted | refused, refused |
| The matching batch | accepted | accepted |
| C2's item alone, superseded and active | both `replaced_not_marked` | none, `replaced_cited_as_current` |
| Planned search 2 worded as new: searches run | first, second, second, third | first, second, third, fourth |
| Two mails with one cover line, either order | one shown, 55 or 59 tokens | both shown, 114 tokens |
| Six kept mails, last two swapped | `m-01` lost, charged to control | all six shown |

Two of the scripts no longer run to their end, and both for a reason
that is one of the fixes:

- `/tmp/cp3_probes.py` line 66 grades a hand-made crashed row without
  its case. That now raises "Give its case, so that what the case
  needs stays in the totals", which is finding 8 itself. With the
  cases handed in, the line prints 5 and 13
  (`probes-after-with-cases.txt`, one argument added to that call and
  nothing else).
- `/tmp/cp3_turns.py` asserts that each saved offer is what today's
  packer gives. After finding 3 that is no longer so: the replay of
  the first pass finds 39 lookups whose offer differs. Its counts of
  chosen and ran (9 and 6, 11 and 8, 11 and 9) are now row fields,
  shown above.

## The findings, one by one

Each has its tests in a block named "After the CP3 review" in the test
file given.

### 1. A retry is a request (T07.3)

**Example.** Five model requests are used, one is left, and it is held
back for the writer. A decision comes back malformed. The adapter asks
again by itself. That second attempt is the sixth request, and the
writer cannot run.

**Fix.** `Ledger.attempts` says how many attempts fit: by the requests
and tokens left, with the writer's share held back for any other call,
and never more than three. The run passes the number down.
`infrastructure/typed_calls.py` is the one place that calls a typed
model, and it sets both the retry count and Pydantic AI's own request
limit from that number. Each step records `attempts_allowed` and
`attempts`. The row has `model_requests`. `aspects` adds the failing
finding `above_a_ceiling` to the trajectory of any run whose charges
exceed a ceiling.

**Tests.** `test_budgets.py` (five on `attempts`), `test_controller.py`
"a retry is a request" (five, with a Pydantic AI `FunctionModel` that
answers `{}` and then a valid reply, at call five and at call six),
`test_typed_calls.py` (six on the helper alone, one of them a retry
that times out and is still counted as a request).

**What it costs.** Late in a run a malformed reply gets no second try.

### 2. Kept mail is taken as it was offered (T07.4)

**Example.** Six mails fit in 2,000 tokens, two of them cut. The
controller keeps all six and names the last two in the other order.
The old code packed the kept mails again from their stored text, the
cut one grew, and the short cancellation behind it had no room.

**Fix.** `packing.keep` takes the kept mail exactly as it was offered,
in the controller's order. It fitted when offered, so it fits. Only
afterwards may a cut mail grow into room that is free. The grader
(`control.read_at`, `control.kept_and_lost_at`, `aspects.loss`) charges
the controller only for mail it read and did not ask to keep. Mail it
asked for that is still missing is charged to packing.

**Tests.** `test_controller.py` "kept mail is taken as it was offered"
(three, both orders), `test_packing.py` (keep).

### 3. A repeat is a mail that adds nothing (T07.2)

**Example.** "See below." above a quoted price, and "See below." above
a quoted cancellation. The second was skipped as a repeat of the
first.

**Fix.** `packing._repeats`: a mail repeats only when every part it
would show, own text and quoted text, is already in shown text. An
exact copy is still skipped.

**Tests.** `test_packing.py` (repeat rule), `test_controller.py` "the
same cover line is no repeat" (both orders, across two lookups).

**What it costs.** This is the change that stops 55 saved runs from
replaying. See [what replays](#what-replays-and-what-does-not).

### 4. A new search that is a planned one (T07.2)

**Fix.** `control.check_decision` is given the open planned lookups. A
"new" lookup with the same query as an open planned one becomes that
planned step, with a note, and the plan entry closes.

**Tests.** `test_control.py` (three), `test_controller.py` "a new
search that is a planned one": the searches are first, second, third,
fourth, and the fourth still runs.

### 5. Support needs kept mail (T06.3)

**Fix.** In `control.check_decision`, when no mail is validly kept in
a turn, the support the model named is dropped and a note says so.
Coverage stays 0 and the next lookup's priority stays 1.60. With a
valid kept mail it is 0.8 and 0.32 as before.

**Tests.** `test_control.py` `test_support_counts_only_when_mail_was_kept`,
`test_controller.py` "support needs kept mail" on the `THREE` fixture.

**On the saved runs.** One turn of 157: D run 2 on H5, the one the
review named.

### 6. The run says which answers are its own (T06.4, T09.1)

**Fix.** `BatchedEstimator` is built with the run's decision model,
the version the server reports for it, and the run's repetition. A
batch made for anything else gives no likelihood, sends nothing and
charges nothing, and the step says "the batch was made for repetition
1, and this run has 2". A saved answer passes
`estimator_adapters.problem`, the rule a live answer passes. When it
fails, the answer is not used and its cost stays charged. The runner
prints `THE SAVED ANSWERS ARE NOT USED`, the results file records
`decision_model.not_used`, and `make arms-check` fails on it.

**Tests.** `test_estimator_adapters.py` "the run says what it is"
(four, the mismatches parametrized).

**The call I made.** A mismatched run goes on without advice and is
flagged. It is not stopped. See
[the calls](#three-calls-for-codex-to-judge).

### 7. Mail cannot imitate the controller's lines (T07.2)

**Fix.** The list of lines that are marked "in the mail's own text"
now holds every line the plan prompt, the decision prompt and the
advice block write: the headings, `LEFT TO SPEND:`, `NEXT STEP, choose
one`, each option line, the per-need lines of the advice, and the
decision model's question. Arm D's prompt holds no advice numbers, and
a mail that brings some gets them marked.

**Tests.** `test_packing.py` "the controller's own lines" (every
control line is marked, ordinary mail near those words is not),
`test_controller.py` `test_no_line_the_controller_is_sent_can_be_imitated`
composes all ten prompts of a run and fails when one writes a line
that mail could show unmarked. `test_mailbox_slice.py` scans the 5,532
mails: 0 lines are marked, so nothing real changes.

**Not measured.** Whether Gemma's answer changes with the forged
lines. The review did not measure it either. The collision is closed.

### 8. A failed run keeps what its case needs (T08.3)

**Fix.** `aspects.failed` builds the report of a run that gave nothing
to grade: every needed thing of the case, reach `run_failed`, lost at
control, each grade that applies failed. A record that cannot be read
has reach `record_unreadable` and no stage. `evaluation._crashed` puts
the report in the row, with `critical_groups_delivered: 0`.
`aspect_reports` refuses to total an old crashed row without its case.
The summary counts `in_failed_runs` and `in_unreadable_records`.

**Tests.** `test_evaluation.py` "a failed run keeps what its case
needs" (four), `test_compare_arms_script.py` (the failed run in a
pair).

### 9. Memory is credited for what it states (T08.3)

**Fix.** `memory_needs.stated`: a note earns credit for a needed
sentence when it is cited at it and states every number of it (two
digits or more, compared as amounts). A sentence without such a number
must be cited whole. Anything less is `MemoryRoute.OVERLAP`, reported
as the note `memory_overlap_only` with what is missing ("its text does
not state 400"), and counted in the summary. The snapshot check keeps
its overlap count.

**Tests.** `test_memory_needs.py` (four), `test_controller.py` "memory
is credited for what it states" (three: the old figure only, both
figures, and a note cited at all of the sentence that leaves a figure
out).

**What it costs.** C1, in every arm that reads memory. See
[the calls](#three-calls-for-codex-to-judge).

### 10. Replaced mail known only from a copy (T08.3)

**Fix.** A superseded item counts for a replaced mail when its claim
holds the needed sentence word for word and it cites a shown mail that
holds that sentence. The same item marked active gives
`replaced_cited_as_current`. Citing the carrier for something else
counts for nothing, and so does a sentence that is not in the cited
mail.

**Tests.** `test_aspects.py` "replaced mail known only from a copy"
(six).

**On the saved runs.** Arm C on C2 moves from fail to pass on
conflicts, and now passes all the grades that apply to it. Its legacy
pass or fail does not move: it is still a fail there, because the
legacy check asks for the id of the replaced mail, which this run was
never shown.

### 11. A call that was refused showed nothing (T06.4, T07.3)

**Fix.** `Turn.sent` says whether the decision call of a turn was
made. When a ceiling refuses it, the turn holds no advice, nothing
left to spend and no input fingerprint. The row counts
`decisions_asked`, counts advice as shown and mail as read by the
controller only for sent turns, and lists mail the packer took by rank
under `packer_kept_ids`. A run saved before this is read from its
charges (`arms.decision_sent`).

**Tests.** `test_controller.py` "a call that was refused showed
nothing" (three).

### 12. A forced stop is not a choice, and one stop rule (T07.4, T08.3)

**Fix, the exit.** When no lookup is left, the run ends with
`no_lookup_left`, whatever the controller answered.
`controller_exit_forced` is true for `no_lookup_left`,
`no_evidence_room_left` and `no_time_left`. For a run saved before,
`control.exit_forced` reads it from what the controller was told was
left.

**Fix, the grade.** `aspects._stop` fails with
`stopped_before_needed_evidence` only when a needed thing is missing
and the run still had a lookup, room for one mail (66 tokens) and
time. Otherwise it passes with the note `out_of_lookups`,
`out_of_evidence_room` or `out_of_time`. It reads the ceilings and the
charges, the same for all seven arms.

**Fix, the count.** `advice_followed` is how often the advised lookup
was chosen. `advice_followed_ran` is how often it then ran.

**Tests.** `test_controller.py` "a stop the ceiling forced is not a
choice" (four), `test_aspects.py` "stopping early is one rule for
every arm" (five), `test_control.py` (four on chosen and ran).

### 13. Two files of one arm (T09.1)

**Fix.** `compare_arms.side_names`: two files of one arm are named
`D@<file>`. `two_by_two` refuses two sides with one name. A failed run
stays in its pair with nothing reached.

**Tests.** `test_compare_arms_script.py` (five).

**On the saved runs.** D `021117` against D `024518`: 6 both, 1 only
`021117` (H1), 0 only `024518`, 10 neither. Swapped: the 1 stays with
`021117`. The three D runs of the first pass against each other: 6
both, 0, 0, 11, the tie the review said was real.

## Each fix undone

On a copy of the final code I undid one fix at a time and ran all
unit tests: 28 changes, 26 caught by a test (`fixes-undone.txt`).

The two that no test catches are two halves of one guard. The limit
on attempts is held twice in `typed_calls.py`: by the retry count and
by Pydantic AI's own request limit. With either half undone the other
still holds the call, so no behaviour changes and no test can fail.
With both undone, four tests fail.

One was missed at first and is caught now. Counting every chosen
advised lookup as one that ran passed all tests, because my test had
only one turn. I added four tests on `control.ran_as_advised`.

## Three calls for Codex to judge

They are written up in [DECISIONS.md](../../DECISIONS.md), each with
what it costs.

1. **Memory credit is strict.** A note cited at part of a sentence
   that holds no number earns nothing. C1 loses its memory credit,
   though a reader would say its note carries the decision. The other
   way round was the bug.
2. **One stop rule, read from the ledger.** Arms A and B now always
   pass the stop grade, because they fill the room in one search. The
   grade no longer separates them from anything. What they lose shows
   as packing losses under the context grade.
3. **A batch made for another run does not stop the run.** It runs
   without advice, is flagged in the row and the file, and fails
   `make arms-check`.

## What was preserved, and what was not done

- All nine results files of the first pass, their traces, their
  reports under `evals/aspects`, `evals/reconcile`, `evals/replay`,
  `evals/compare` and `evals/arms`, and the decision model's answers
  `evals/decision/20261218T023538Z-r1.json`. New reports have the label
  `cp3-recheck` or a new time stamp.
- The scoring constants and the two older agents were not touched.
- `evals/held_out/` was not opened. No compile was started (T04.3
  stays deferred). `make judge` was not run on the new results.
- Not done, and not part of this recheck: T08.4, and the proposal to
  make one plan per case and hand it to C to G.
