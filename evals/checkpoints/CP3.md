# CP3: evidence for review

Marked READY by Claude on 2026-12-18, 08:52 IST. Covers T06.1 to T06.5,
T07.3, T07.4 and T09.1. Review under the
[quality criteria](../../tasks.md#what-blocks-a-checkpoint). Only Codex
records the verdict, in [progress.md](../../progress.md#codex-checkpoints).

The code under review is the commit named next to CP3 in
[progress.md](../../progress.md#resume-here). The database and `runs/`
are not in git, so review in this working tree.

Prompt to paste into Codex (from [tasks.md](../../tasks.md#codex-reviews)):

```text
Review CP3 for quality only per tasks.md. Verify arm differences, comparable inputs and allowances, stop decisions and grading of evidence actually delivered. Record the verdict in progress.md.
```

## What this checkpoint is about

A trigger mail arrives. Seven arms gather evidence for it, and the same
writer writes the brief from what they gathered. An example, case D3 in
arm D: the model planned two searches, read what the first found, and
then asked for a third that was not in its plan ("Sitara deal 229971
details"), because the mail it had just read named that deal.

| Arm | What it does | Adds to the one before |
|---|---|---|
| A | One search with the trigger's own text, then the writer | |
| B | A, plus up to 500 tokens of memory notes read before the search | Memory |
| C | The writer's model plans the searches first. Every planned search runs. The packer picks the mail | A plan |
| D | After each search the model says which mail to keep and what to do next: a planned search, a new one, or stop | Decisions |
| E | D, plus a block of numbers at each decision, from the plan's own estimates | Advice |
| F | E, with the estimates of a second model (`d3:9b`) | Another source |
| G | E, with estimates drawn from a seed | The control |

CP3 asks four things. Do the arms differ only where they are meant to?
Do they get the same mail, memory and allowances? Are the stop decisions
real? Is an arm credited only for evidence that reached its writer?

## The result in one table

One live run per arm on the 17 development cases, all on the 500 mails
of `dev-500-v7`, made in one pass with the code of this commit. Arm D
ran three times to see how much a run moves. `make arms-check` prints
this table from the saved files.

| Arm | Cases passed (of 17) | Needed things in front of the writer (of 13) | Used by the brief | Lost at: control | search | packing | writing | Searches per run | Model calls per run | Seconds per run |
|---|---|---|---|---|---|---|---|---|---|---|
| A | 4 | 5 | 2 | 0 | 3 | 5 | 2 | 1.00 | 1.00 | 4.4 |
| B | 6 | 6 | 4 | 0 | 3 | 4 | 2 | 1.00 | 1.00 | 4.1 |
| C | 7 | 9 | 6 | 0 | 3 | 1 | 3 | 1.59 | 2.00 | 7.2 |
| D | 6 | 6 | 5 | 1 | 5 | 1 | 1 | 1.47 | 3.47 | 12.6 |
| E | 6 | 6 | 5 | 1 | 5 | 1 | 1 | 1.41 | 3.41 | 11.3 |
| F | 6 | 6 | 5 | 1 | 4 | 2 | 1 | 1.41 | 4.41 | 12.9 |
| G | 6 | 7 | 5 | 1 | 4 | 1 | 2 | 1.41 | 3.41 | 11.6 |
| D, run 2 | 6 | 6 | 5 | 1 | 5 | 1 | 1 | 1.76 | 3.76 | 12.6 |
| D, run 3 | 6 | 6 | 5 | 1 | 5 | 1 | 1 | 1.76 | 3.76 | 12.5 |

"Needed thing": a mail a case names as needed, or as replaced. "In front
of the writer": its sentence was in mail text or in a memory note the
writer call was made with.

How I read it:

- **C put the most in front of the writer: 9 of 13 needed things,
  against 6 for B and 5 for A.** Read the next two points before
  taking that as "a fixed plan beats deciding".
- **Two of C's three extra things over D come from how the plan was
  worded, not from the arm.** The plan request is the same in C to G,
  to the byte: its fingerprint per case is the same in every arm. For
  A1 and H1, C's plan happened to word a search that finds the needed
  mail. The plans of the deciding runs worded it another way and did
  not find it. Where G's plan for H1 worded the search as C's did, G
  found it too.
  This is the run-to-run variation of point 1 below. C's own earlier
  run of today had 7 of 13.
- **The third is the deciding step itself: H5.** In all six deciding
  runs the search found the needed mail, the model read it and did not
  keep it. C's packer kept it. This is the case behind C's seventh
  pass.
- **E, F and G cannot be told apart from D.** All six deciding runs
  pass the same six cases, which are also B's. The numbers had almost
  nothing to weigh. Plans are short: 1 or 2 searches in 13 or 14 of 17
  cases. The advice was shown at 24 decisions per arm. At 10 or 11 of
  them a planned search was still open, and at 2 there was more than
  one to choose from. It never rated a later search above the next
  one, and the model never stopped with a planned search open. So on
  these cases E, F and G could not behave differently from D by
  reordering or by stopping early, and they did not.
- **Deciding costs.** About 9,000 to 10,000 model tokens per run in D,
  E and G against 4,900 in C and 3,300 in A. F adds the decision
  model's request: 14,200.

One proposal follows from the second point. I did not build it,
because it changes the comparison and belongs after this review: make
the plan once per case and repetition and hand the same plan to C to
G, the way the decision model's answers are made ahead. The arms would
then differ only after the plan.

None of this is a final result. It is one pass over 17 cases whose
labels I wrote, on 500 mails. T09.2 runs every arm three times on the
full mailbox.

## Seven things to know first

1. **One run is one sample.** The writer's model does not repeat
   itself, even at temperature 0 with a fixed seed
   ([decision](../../DECISIONS.md)). In the seven controller files of
   this pass the plan request has one fingerprint per case, 17 of 17.
   The plan it produced is the same in all seven for 3 of 17 cases, and
   A1, A2, B2, E1 and H1 got six different plans. Arm D's three runs
   planned 28, 30 and 29 searches and ran 25, 30 and 30. All three
   passed the same six cases and put the same 6 of 13 needed things in
   front of the writer. Counting the superseded runs listed at the end,
   arm D passed 9, 6, 7 and 6 cases before this pass, and arm C 6, 6
   and 7. The cases that come and go are A1, H1 and H5. `make replay`
   is repeatable because it takes the saved replies and asks no model.
2. **The advice could not show an effect on these cases**, for the
   reason in the list above. That is a fact about the cases as much as
   about the advice. A case set with longer plans is needed to tell.
3. **Arm F has one decision fewer.** Its request to the decision model
   is one of the six model calls. No run of this pass was refused a
   decision for it (the most any F run used is 6).
4. **The three "nothing needed" cases fail in every arm, for two
   reasons.** A and B always search once, which those cases forbid. C
   to G planned no search for B1 and B2 (except E on B2) and the stop
   and trajectory grades pass. The old pass or fail check still fails
   them: the writer cites the memory notes it was shown, and the check
   wants a brief with no evidence at all. I did not change the check.
   It treats B to G alike. Whether a memory note counts as gathering is
   a question for the review. For B3 memory shows no note, and every
   controller arm planned a search it did not need.
5. **I changed one grading rule while building the fixtures.** A
   replaced mail that the writer was shown and did not mark as replaced
   was charged to the writer even when the mail that replaces it never
   reached the writer. It is now charged to the part of the run that
   kept that mail away. Pass or fail does not move, only the stage
   named ([decision](../../DECISIONS.md)). Regrading 18 saved results
   files gave the same rows as saved.
6. **Labels and mail are as at CP2.** The 17 cases are mine, not the
   owner's (T08.2 open). The judge's 18 owner labels are open (T08.5).
   The 500 mails were chosen to hold the case mail.
7. **Earlier runs of today are superseded.** The controller's reply
   format changed four times on measured failures
   ([decision](../../DECISIONS.md)). Runs made under earlier formats
   keep their results files and regrade to the same rows. Their saved
   replies no longer parse, so they do not replay. They are listed at
   the end and are in no comparison.

## Run these

All read only. They need the database (`make db`) and no model, except
the replay, which embeds each query again.

| Command | What it shows |
|---|---|
| `make arms-check RESULTS="evals/results/20261218T024029Z.json evals/results/20261218T024151Z.json evals/results/20261218T024306Z.json evals/results/20261218T024518Z.json evals/results/20261218T024907Z.json evals/results/20261218T023538Z.json evals/results/20261218T025231Z.json evals/results/20261218T025601Z.json evals/results/20261218T025946Z.json"` | 2,061 checks on the nine files, 0 problems. Saved: [evals/arms](../arms/20261218T024029Z.json) |
| `cd backend && uv run pytest tests/unit/test_control.py tests/unit/test_controller.py tests/unit/test_estimator_adapters.py tests/unit/test_aspects.py` | 36 + 71 + 32 + 51 passed |
| `make reconcile RESULTS=evals/results/<file>.json` | Every row built again from its trace equals the saved row. OK for all nine |
| `make replay TRACE=runs/<id>/trace.json` | Search, decisions and packing run again from the saved replies give the same writer input. 153 of 153 traces of the nine files, reports in `evals/replay/*-cp3.json` |
| `make compare A=evals/results/<a>.json B=evals/results/<b>.json` | Two arms case by case. Saved under [evals/compare](../compare/) |
| `make aspects RESULTS=evals/results/<file>.json` | Six separate grades and the stage that lost each needed thing. Saved under [evals/aspects](../aspects/) |

The nine results files, in `evals/results/`:

| Arm | File | A1 trace | E1 trace |
|---|---|---|---|
| A | `20261218T024029Z.json` | `runs/20261218T024030Z-6a1f45a7` | `runs/20261218T024117Z-73bf21a5` |
| B | `20261218T024151Z.json` | `runs/20261218T024152Z-00d4d41f` | `runs/20261218T024227Z-ddd706f8` |
| C | `20261218T024306Z.json` | `runs/20261218T024307Z-6f98b788` | `runs/20261218T024417Z-b886a73a` |
| D | `20261218T024518Z.json` | `runs/20261218T024519Z-d9830528` | `runs/20261218T024726Z-267bfb83` |
| E | `20261218T024907Z.json` | `runs/20261218T024907Z-0ca30c21` | `runs/20261218T025101Z-3be07638` |
| F | `20261218T023538Z.json` | `runs/20261218T023639Z-fcc3b58c` | `runs/20261218T023850Z-be9cfd7d` |
| G | `20261218T025231Z.json` | `runs/20261218T025231Z-2b837dc4` | `runs/20261218T025424Z-59fb31ae` |
| D, run 2 | `20261218T025601Z.json` | `runs/20261218T025601Z-7f90c31e` | `runs/20261218T025807Z-52c68c52` |
| D, run 3 | `20261218T025946Z.json` | `runs/20261218T025947Z-44ac72b4` | `runs/20261218T030157Z-89562955` |

A1 fails in every arm and E1 passes from B on. In A and B the needed
mail of A1 is found and does not fit (packing). In C it reaches the
writer and the brief does not use it. In D to G no search of that run
found it: their plans worded the searches differently.

## What was checked, by review question

### Do the arms differ only where they are meant to?

| Arm | What is pinned | Shown by a test | Shown on the live runs |
|---|---|---|---|
| C | The plan is made and fingerprinted before any search. Nothing is decided afterwards. The packer and the writer are B's | `test_arm_c_fixes_its_plan_before_the_first_search`, `test_arm_c_decides_nothing_after_a_lookup`, `test_arm_c_gives_the_writer_what_arm_b_would_for_the_same_mail` | In 17 of 17 traces the plan's step comes before the first search and its fingerprint is the plan's. 27 planned searches, 27 ran, 0 decisions |
| D | Keeps only what the model names, can run a search that was not planned, can stop, can plan nothing. Reads no numbers, is told what is left to spend | `test_arm_d_keeps_what_the_controller_names_and_no_more`, `test_arm_d_can_run_a_lookup_that_was_not_in_the_plan`, `test_arm_d_that_plans_nothing_stops_without_a_lookup`, `test_arm_d_is_shown_no_numbers_and_is_told_what_is_left` | **A changed next search without numbers:** D3 in runs 2 and 3 ("Sitara deal 229971 details"), B3 in runs 2 and 3. **A run with no search:** B1 and B2 in all three runs, writer called, row graded. 0 runs with numbers |
| E | Reads what D reads plus the advice block. The numbers are the plan's own, by the formula of ADR 2006. The model may go against them | `test_arm_e_reads_what_arm_d_reads_plus_the_advice`, `test_a_priority_worked_by_hand` (0.8 x 10 x 1 x 0.8 + 0.5 x 6 x 1 x 0.2 = 7.0), `test_support_raises_coverage_and_lowers_the_priority`, `test_a_contradiction_stays_visible_and_covers_nothing`, `test_arm_e_may_choose_against_the_advice`, `test_risk_and_cost_are_traced_apart` | In 17 of 17 runs the numbers equal the plan's levels. Advice shown 24 times, the advised search taken 9 times, overridden 0 times |
| F | One request to the decision model before the plan, charged to the run. Without an answer the run has no numbers and is flagged | `test_arm_f_asks_the_decision_model_once_before_the_plan`, `test_arm_f_without_numbers_is_unadvised_and_flagged`, `test_arm_f_pays_for_the_decision_model_with_one_decision`, and `tests/unit/test_estimator_adapters.py` | 17 requests, 17 answers, 0 flagged runs. Advice shown 24 times, taken 11, overridden 0 |
| G | Numbers from a seed and the trigger. Same text and same arithmetic as E | `test_arm_g_draws_the_same_numbers_for_the_same_seed`, `test_arm_g_presents_and_computes_as_arm_e_does` | In 17 of 17 runs the numbers are the ones seed 0 gives for that trigger, computed again by the check. Advice shown 24 times, taken 11, overridden 0 |

The plan prompt is one text for C to G and the decision prompt one text
for D to G. Their fingerprints are in every results file and the check
compares them.

A model override of the advice is shown by tests only. No live run
overrode it.

### Do the arms get the same mail, memory and allowances?

`make arms-check` reads the nine results files and their 153 traces.
It found no problem. Per run and per case it checks:

- every search of a run is held to one eligibility (mailbox, cutoff,
  the snapshot's mail, the trigger left out), and it is the same for
  that case in every arm,
- every search is charged as one lookup, also one that finds only mail
  seen before (`test_a_lookup_that_finds_only_seen_mail_costs_a_lookup`),
- evidence, lookups, model requests and tokens are inside the ceilings
  of ADR 2008, and the evidence charged equals the mail packed plus the
  memory read,
- B to G read the same memory slice, the same text and the same
  charge for a case (`test_memory_costs_the_same_in_every_arm_that_reads_it`),
- the files agree on model, embedding model, case set, snapshot,
  ceilings, memory share and prompts.

The most any run of the pass used: 4 lookups (ceiling 4), 6 model
calls (6), 2,000 evidence tokens (2,000), 23.0 seconds (120). No run
was stopped by a ceiling before its writer. 0 runs crashed, 0 were
flagged as degraded.

To show the check can fail, I gave it doctored copies of the saved
runs. It noticed 22 of 22, each by the line
that names it: a search held to a later cutoff, evidence above the
ceiling, a search that was not charged, another memory text, a plan
recorded after the first search, numbers in arm D, numbers in E that
are not the plan's, a seed in G that does not give the run's numbers,
other ceilings, another snapshot, another prompt, a missing case, and
for arm F: another answer, input, cutoff, memory slice, model version
or repetition, a missing entry, a run without numbers that is not
flagged, and a charge that is not the request's.

### Are the stop decisions real?

- **No search at all.** B1 and B2 need nothing. C, D, F and G planned
  no search for both, E for B1 only. Those runs made no search, called
  the writer and have a graded row. Their stop and trajectory grades
  pass. See point 4 above for why the case still fails.
- **Stop after the plan.** In D to G the model said stop in 9 to 12 of
  17 runs, each time with no planned search left open.
- **Stopped by the room.** 1 to 4 runs per arm ended because no
  evidence room was left. Those are the only runs that left a planned
  search unrun.
- **Stopped by the ceiling, not by choice** is told apart in the trace:
  `test_the_lookup_ceiling_ends_the_lookups_whatever_is_asked`.
- The trajectory grade passes 16 of 17 runs in C, D, F and G, 15 in E
  and 14 in A and B, who cannot skip their search.

What the pass does not show: a model that stops early with a planned
search still open. It did not happen once.

### Is an arm credited only for evidence that reached its writer?

Four fixtures on made-up mail, each run through the arms and graded as
an eval run is (`tests/unit/test_controller.py`, last section):

| Situation | What reaches the writer | What the grader says |
|---|---|---|
| Twelve long mails, the needed one is eighth | The first ones by rank. Not the eighth | Found 1, shown 0, lost at packing, in all seven arms. A controller that keeps one mail and searches again gets it in front of the writer, and the grader then counts it |
| The needed mail exists and no search returns it | Other mail | Lost at retrieval in all seven arms. A brief that cites it anyway has the citation struck, fails the sources grade and earns nothing |
| Two mails that contradict each other | Both, or only the old one when the controller drops the new one | Both shown and the conflict named: passes. Both shown and not marked: the writer's loss. The new one read and dropped: the controller's loss, not the writer's |
| A ceiling stops the run | Nothing when the writer could not run. One lookup's mail when the lookup ceiling is 1 | Writer not called: mail found and packed, shown 0, delivered 0, the case fails. Lookup not allowed: lost at retrieval |

On the live runs, `make reconcile` builds every row again from its
trace and compares: all nine files match. `make aspects` names the
stage of each loss, and a needed mail the controller read and did not
keep is charged to the controller (H5 in every deciding run).

### Is each arm F run bound to its own answer of the decision model?

The decision model was asked about all 17 cases first, one request
each, and the answers were saved
([evals/decision/20261218T023538Z-r1.json](../decision/20261218T023538Z-r1.json)).
A run gets an answer only when the request text, the cutoff, the
model's digest and the repetition all match
(`test_an_answer_made_for_something_else_is_never_used`, one case each
for input, goal, cutoff, memory slice, model version and repetition).
`make arms-check` found each of the 17 runs bound to its own entry, with
the entry's numbers and charged the entry's tokens.

How the request fits the model's 4,096 tokens, measured on the real
endpoint with invented text:

- Each question is its own pass over the shared text, and the reply's
  token count is the sum: one text gave 905 tokens with one question,
  1,803 with two, 4,512 with five.
- The 17 requests of the pass counted 1,997 to 7,007 tokens, so about
  400 to 1,400 per pass. The run is charged the whole count.
- A text a little too long is refused with status 500, a much longer
  one with 400. Either way the adapter gives no numbers, charges the
  request and the run is flagged. The longest text the pipeline's own
  check lets through was answered: the check refuses first.
- The decision model repeats itself. Two batches and one live call
  gave the same 17 answers to the last digit.

### Is batch time kept apart from a user's waiting time?

| | Seconds |
|---|---|
| Batch: loading the decision model, once | 19.4 |
| Batch: the 17 requests | 36.3 in all, 1.1 to 2.9 each |
| Batch: wall time | 56.8 |
| One arm F run in the pass, its own clock | 12.9 on average. The request's seconds are charged to the run's ledger and count against its 120, and are not in this clock |
| One arm F run of E1 in the pass, its own clock | 13.6 |
| The same case run live (`make agent ARM=F CASE=E1`), neither model loaded | 38.1: the decision model 14.4 with its load, the plan 13.4 with the writer model's load |
| A1 run live, the decision model loaded and the writer's not | 32.4: the decision model 2.5, the plan 17.8 with the load |

The two models do not fit the 12 GB card together, so a live run pays
a model swap that a batched run does not. That is why the pass asks
the decision model ahead.

The load time is charged to no run.

## Deliberate breaks

I changed one rule at a time in a copy of the code and ran the focused
tests against the copy: 53 breaks, 53 caught. One was missed at first
(the decision check ignoring the lookup ceiling, which the ledger
caught anyway) and got an assertion on what the trace records. The
working tree was never changed for this.

## Pinned for the pass

| | |
|---|---|
| Snapshot | `dev-500-v7`, `ms-15e02c6e2aabdc09`, memory share 500 tokens |
| Writer and controller | `gemma4-e4b-8k`, digest `84654eb697bb`, temperature 0, seed 0, thinking off |
| Embedding | `embeddinggemma`, digest `85462619ee72` |
| Decision model | `d3:9b`, digest `0f459473f035`, context 4,096 |
| Ollama | 0.40.21 |
| Ceilings | 4 lookups, 2,000 evidence tokens, 6 model calls, 30,000 tokens, 120 s |
| Plan and decision prompts | sha256 `815c60de…` and `8922d02f…`, 1,000 and 700 output tokens |
| Seed of arm G | 0 |
| Repetition | 1 for A to G, 2 and 3 for the extra runs of D |

## Superseded runs of today

All kept, none in a comparison.

- Made under earlier reply formats, so they cannot be replayed:
  `20261218T014236Z` and `20261218T014613Z` (C, 6 and 6 of 17 passed),
  `20261218T015609Z` and `20261218T020155Z` (D, 9 and 6). The run with
  9 is the best of the day. In it the model left the field for the
  next step empty at 9 of 9 decisions that went on with the plan, so
  code picked the next search, not the model. That is why its format
  was replaced.
- Made before the last fixes (the menu line about a repeated search,
  and a kept id written as "MESSAGE m-…" being dropped) and replaced
  by the pass above: `20261218T015003Z` (C, 7), `20261218T021117Z` and
  `20261218T021703Z` (D, 7 and 6), `20261218T022044Z` (E, 5),
  `20261218T022427Z` (G, 7).
- A first pass of arm F that I stopped before its runs, to fix the
  grading rule of point 5. Its batch is kept
  (`evals/decision/20261218T023020Z-r1.json`): the same 17 answers as
  the batch of record, to the last digit.
