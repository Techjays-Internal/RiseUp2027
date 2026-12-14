# Claude execution checklist

Start with [progress.md](progress.md). The [roadmap](docs/plans/roadmap.md) defines the outcomes. The [ADRs](docs/adr/) define the design. The original agents, scores and handoffs describe earlier experiments. Keep both agents runnable, their results intact and their scoring constants frozen.

## What blocks a checkpoint

**This proof of concept aims to get the most useful evidence to the writer.** Apply this rule to every task, checkpoint and recheck from December 18, 2026 onward. It takes precedence over older review prompts and acceptance criteria.

- **Assess quality.** Measure whether the writer received the decisive facts for the goal, including changes and conflicts. Check source support, irrelevant context, honest gaps and when no lookup is needed. Separate retrieval misses, packing omissions and writing errors.
- **Block only on a quality issue.** Identify the case, trace or reachable experiment path, explain how it could change the evidence, grade or fairness of the comparison, and give a focused check for the fix. A plausible bug in a planned arm counts even before it changes a measured score. A weak baseline or an arm losing fairly is a result to learn from.
- **Skip production reviews.** Leave out deployment, scale, general fault tolerance, extra setup paths, CLI convenience, style and polish. Cost, latency and retries matter to a verdict only if they change what an arm can see or do, or bias its quality score. For example, dropping failed trials biases the comparison. A timing display error alone can wait.
- **Improve on development cases.** Prioritize the largest losses of decisive evidence. Compare changes on the same cases and budgets, keep the best supported improvement and report all trials, including failures and regressions. Keep the split, frozen baseline and single held-out run intact.

## Paste into Claude

Start Claude Code in the `utility-driven-rag-agent` directory. Use this prompt for every session.

```text
Read CLAUDE.md, tasks.md and progress.md.

Resume execution of the utility-controlled RAG experiment.

- Choose the next unblocked task that advances evidence quality or its measurement.
- Follow "What blocks a checkpoint" in tasks.md. Defer production hardening.
- Read the relevant roadmap sections and ADRs.
- Implement, test and verify each task.
- Update tasks.md and progress.md after every completed task.
- Continue autonomously through related and independent tasks.
- Respect Codex validation checkpoints and the Friday compilation decision.
- When a checkpoint is ready, prepare its review prompt and evidence.
  Wait for Codex PASS before starting dependent work.
- Never weaken tests, fabricate results or access held-out cases prematurely.
- If blocked, document the blocker and continue independent work.
- Before ending the session, leave a clear handoff in progress.md.

Do not replan the entire project or ask me to reconfirm settled decisions.
Begin execution.
```

## Paste into Codex

```text
Validate the next checkpoint marked READY in progress.md. Apply
"What blocks a checkpoint" in tasks.md. Assess only evidence quality
and bugs that could change it or bias its measurement. Skip production
readiness. Inspect the implementation and results, run focused checks
and record the verdict in progress.md. For each blocker, show the path
to a quality impact and the smallest check that would clear it.
Keep held-out cases sealed and never repeat the held-out evaluation.
```

## How to run the checklist

- A checked box means the stated check passed and its evidence is in progress.md. Dependencies are cumulative through the listed IDs. A CP dependency requires a recorded PASS. Optional work may stay unchecked without delaying any checkpoint. Group headings carry the applicable roadmap steps and ADRs.
- Start T01.1, T03.1 and T08.1 early. Prioritize the pilot and benchmark while database work proceeds. Serialize competing GPU jobs. If blocked, record the reason, try an independent task and resume when the prerequisite changes.
- Run focused tests for each change. Use `make agent ARM=A CASE=A1` for a trace and `make evals ARM=A SET=all` for the 17 development cases. Broader checks include `make test`, `make check-backend` and `fnm exec --using=24 -- make check` (regenerates the client). Run checks relevant to the quality claim under review.
- Record exact commands, exit status, relevant counts and evidence paths. Distinguish fake-model tests from local model runs. Do not copy private mail or secrets into the log. Keep the held-out examples and labels out of development prompts and reports. Never weaken checks to make a result pass.
- Claude owns implementation and fixes. The owner supplies human labels. Codex reviews each checkpoint separately. These are manual handoffs. Do not self-approve, submit or push as part of this loop. Commit when a checkpoint is marked READY (owner's instruction of 2026-12-18, which replaces the earlier no-commit rule). A commit is a save point, not an approval.

## T01 — Environment and database · Step 1 · ADR [2005](docs/adr/ADR-1217-2005-postgres-and-pgvector.md)

- [x] **T01.1** (needs none) Record the starting tree, model IDs, Node 24, Python, DB and Docker availability. Run `make test` and compare with the recorded 208 tests. Identify any existing failure separately.
- [x] **T01.2** (needs T01.1) Add a configurable database URL, pinned pgvector Compose service and local pgserver launcher. Keep Python 3.12 launcher isolation from the 3.14 app. Verify a local connection and vector query. Track the second setup in T11.3.
- [x] **T01.3** (needs T01.2) Add repeatable migrations for immutable source mail, access scope, timestamps, full-text search and vectors. Apply to an empty database twice and verify schema and stable IDs.

## T02 — Shared retrieval · Step 1 · ADRs [1914](docs/adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md), [1916](docs/adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md), [2005](docs/adr/ADR-1217-2005-postgres-and-pgvector.md)

> Codex reopened T02.1, T02.3 and T02.4 on 2026-12-18. Preserve the [original review](progress.md#cp1-review-2026-12-18) and use the [current recheck scope](progress.md#cp1-recheck) for the next handoff.
>
> Claude ticked the three again on 2026-12-18 after the recheck. Evidence: [CP1-recheck.md](evals/checkpoints/CP1-recheck.md). The ticks record Claude's checks, not a verdict: CP1 still needs Codex PASS.

> 2026-12-18 · [Codex revalidation](progress.md#cp1-revalidation-2026-12-18) verified T02.1 and T02.3. Only T02.4 reopened for passing grades on forced stops.
>
> 2026-12-18 · Claude ticked T02.4 again after the fix ([evidence](evals/checkpoints/CP1-recheck-2.md)). Codex verified the fix and recorded [CP1 PASS](progress.md#cp1-pass-2026-12-18). T07.2 can proceed.

- [x] **T02.1** (needs T01.3) Verify that `make ingest` gives the experiment 5,532 unique records and matching 768-dimensional vectors. Check model, checksum, message IDs and scope against the source mailbox.
- [x] **T02.2** (needs T02.1) Implement full-text and exact cosine search with reciprocal rank fusion. Apply access and strict observation cutoff before ranking. Test stable tie ordering and exclusion of inaccessible, simultaneous and future mail.
- [x] **T02.3** (needs T02.2) Wire arm A through one trigger search, a bounded packer and the common Gemma evidence writer. Trace candidates, selected spans and exact writer input. Replay A1 and verify every accepted citation came from that input.
- [x] **T02.4** (needs T02.3) Run A1 through the CLI and all 12 golden and five search-hard cases through the eval runner. Verify eligible rankings and compare the reported evidence with the writer inputs. Account for every case, including runs that stopped early.

## T03 — Memory pilot · Step 2 · ADRs [1915](docs/adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md), [2005](docs/adr/ADR-1217-2005-postgres-and-pgvector.md)

> 2026-12-18 · [Codex CP2 review](progress.md#cp2-review-2026-12-18) reopened T03.3 for source attribution and signed amounts. Recheck T03.4 credit for unsupported claims using provisional labels.
>
> 2026-12-18 · Claude ticked T03.3 again after the fixes ([evidence](evals/checkpoints/CP2-recheck.md)): compiler `gemma-claims-5`, pilot attempt 5. The T03.4 scoring rule is fixed and tested. T03.4 itself stays unticked: it asks for owner-reviewed labels. A tick is not a verdict: CP2 waits for Codex.
>
> 2026-12-18 · [Codex CP2 revalidation](progress.md#cp2-revalidation-2026-12-18) verified the recall fix and reopened T03.3. Test repeated quotes under opposite amounts and citations that omit part of a number or its sign. Preserve all pilot attempts.
>
> 2026-12-18 · Claude ticked T03.3 again after the second fixes ([evidence](evals/checkpoints/CP2-recheck-2.md)): compiler `gemma-claims-7`, pilot attempt 7. A number is whole with its decimals, sign and ledger parentheses, and a row under an amount is not cited under its opposite. T03.2 and T03.4 stay unticked. A tick is not a verdict: CP2 waits for Codex.
>
> 2026-12-18 · [Codex CP2 PASS](progress.md#cp2-pass-2026-12-18) verified T03.3 and the provisional pilot. T03.2 and T03.4 remain open for owner review.

- [x] **T03.1** (needs none) Define exact filter keys and matching routes before the schema. Build development fixtures for A1/E1, changed amounts, aliases, cancellations and conflicting claims. Check that no one optional identifier is required for a match.
> **Owner review declined, 2026-12-17.** The owner said: "I'm not going to review anything." T03.2 and T03.4 stay unchecked because their text asks for owner-reviewed labels. The 20 examples, their expected facts and four scored attempts exist, with labels written by Claude. Work that needs T03.4 proceeds on that provisional result. Codex judges it at CP2. See progress.md.

- [ ] **T03.2** (needs T03.1) Prepare 20 ordinary, critical, changing and contradictory examples. Obtain owner-reviewed expected facts and critical labels before scoring. Record the version and counts.
- [x] **T03.3** (needs T03.1) Implement local Gemma extraction of commitments, requests with deadlines, decisions and state facts. Validate IDs, source spans, labels, validity, observation time and version links. Test malformed output and unsupported claims.
- [ ] **T03.4** (needs T03.2, T03.3) Score the pilot. Require ≥80% critical recall, ≥90% supported claims, 100% valid references and zero leakage. Log numerators, denominators and failures for every attempt. Revise on development examples and repeat after failure.

## T04 — Scheduling and compilation · Step 2 · ADRs [1915](docs/adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md), [1918](docs/adr/ADR-1217-1918-outcomes-not-the-weekly-timeline.md)

- [x] **T04.1** (needs T03.4) Checkpoint extraction by source hash and compiler version. Benchmark 100 representative messages across lengths and thread sizes. Verify restart skips completed work. Record elapsed time including retries, completions, failures and tokens.
- [x] **T04.2** (needs T04.1) Fill the Friday decision table in progress.md and record the choice in roadmap step 2. Estimate seconds per completed message × remaining messages. Subtract live checks and demo time from available GPU time before Friday, December 18, 2026, 6 PM IST. Defer if uncertain or tight. If Friday has passed, use the post-Friday path.
> 2026-12-18 06:36 IST · Claude rechecked the time for T04.3 and deferred it to after Fri 18:00 IST ([Friday table](progress.md#friday-decision--compile-before-friday-if-cp2-passes-by-fri-1100-ist-otherwise-defer)). It stays open. Nothing before CP3 needs it.

- [ ] **T04.3** (needs CP2) Recheck time after review. If it fits, run full compilation alongside independent work. If deferred, wait until after Friday for this task only. Resume valid checkpoints, report ingestion costs and reconcile every one of the 5,532 records, including valid zero-claim outputs. Verify no unresolved errors or duplicate versions.

## T05 — Memory integration · Step 2 · ADRs [1915](docs/adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md), [1916](docs/adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md)

> 2026-12-18 · [Codex CP2 review](progress.md#cp2-review-2026-12-18) reopened T05.2 for conflicting amounts and T05.3 for verification on corrected claims. Preserve the reviewed snapshot.
>
> 2026-12-18 · Claude ticked T05.2 and T05.3 again ([evidence](evals/checkpoints/CP2-recheck.md)). The replacement snapshot is `ms-009a107fbda4b79b`, label `dev-500-v5`, the same 500 mails. The reviewed snapshot `ms-9fae0eedbf19abe6` is kept as it was.
>
> 2026-12-18 · [Codex CP2 revalidation](progress.md#cp2-revalidation-2026-12-18) verified T05.2 and reopened T05.3. Preserve both snapshots. Verify the corrected compiler on the same 500 mails and distinguish supersession and expiry from failed matching or extraction in the report.
>
> 2026-12-18 · Claude ticked T05.3 again ([evidence](evals/checkpoints/CP2-recheck-2.md)). The snapshot under the corrected compiler is `ms-15e02c6e2aabdc09`, label `dev-500-v7`, the same 500 mails. The report now says replaced, withdrawn, run out, not matched or no claim. `ms-9fae0eedbf19abe6` and `ms-009a107fbda4b79b` are kept as they were. A tick is not a verdict.
>
> 2026-12-18 · [Codex CP2 PASS](progress.md#cp2-pass-2026-12-18) verified T05.3. T05.4 can proceed on `dev-500-v7`. T04.3 remains subject to the Friday time check.
>
> 2026-12-18 · Claude ticked T05.4 ([evidence](progress.md#task-evidence), [two decisions](DECISIONS.md)). Arm B is arm A plus the memory slice, read before the search, with 500 of the 2,000 evidence tokens. One live run each on the 500 mails of `dev-500-v7`: A passed 4 of 17, B 6 of 17. A needed sentence reached the writer for 5 of 13 needed things in A and 6 of 13 in B. H1 is lost in both. One of B's two extra passes (H2) cites the needed mail without its needed sentence. Preliminary: one run, 500 mails, labels the owner has not reviewed. A tick is not a verdict.

- [x] **T05.1** (needs T01.3, T03.3) Persist versioned claims and source links. Use sent time as the Enron observation proxy. Verify that a later correction changes current state while preserving previous versions.
- [x] **T05.2** (needs T05.1) Implement deterministic filtering, deduplication and stable ordering under the memory allowance. Test cutoff-aware aliases and supersession, conflicting amounts and equal A1/E1 slices. Append later mail and compare ordered entries and eligible IDs.
- [x] **T05.3** (needs T05.2, T04.2, T02.1) Freeze a development snapshot of at most 500 emails including A1/E1 history and pilot/benchmark sources. Save IDs, scope, compiler version and digest. Confirm no search route escapes this snapshot and replay T05.2 on it.
- [x] **T05.4** (needs CP1, CP2) Add B by giving A's writer the filtered slice without anticipation. Compare A and B on the same snapshot. Check critical evidence delivered independently of what the writer cites.
- [ ] **T05.5** (needs T04.3, T05.4) Repeat historical replay and exclusion tests on the complete corpus. Pin the full snapshot and verify the writer receives only eligible evidence.

## T06 — Controller · Step 3 · ADRs [1914](docs/adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md), [1917](docs/adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md), [2006](docs/adr/ADR-1217-2006-decision-model-advice.md)

- [x] **T06.1** (needs T05.4) Add C with typed anticipated needs, known facts, gaps and a fixed plan. Verify the plan is frozen before search and the writer and packer match B.
- [x] **T06.2** (needs T06.1) Add D with replanning, keep decisions and early stopping. Demonstrate a changed next lookup and a zero-lookup exit without numerical advice.

> 2026-12-18 · [Codex CP3 review](progress.md#cp3-review-2026-12-18) reopened T06.3 and T06.4 for unsupported coverage, refused advice and validation of saved D3 answers.

- [x] **T06.3** (needs T06.2) Add E with Gemma likelihoods and the advisory priority in ADR 2006. Test a hand-calculated priority, coverage updates, contradictions and model override. Trace risk and cost separately.
- [x] **T06.4** (needs T06.3) Add F with one pre-search D3 request for five needs within 4,096 tokens. Verify which advice reached the controller. Mark missing or invalid advice and keep degraded runs visible so fallback behaviour cannot be mistaken for D3's contribution.
- [x] **T06.5** (needs T06.3) Add G by substituting seeded random likelihoods. Verify repeatability, identical presentation and unchanged calculation relative to E.

> 2026-12-18 · Claude ticked T06.1 to T06.5 ([evidence](progress.md#task-evidence), [decisions](DECISIONS.md), [CP3 evidence](evals/checkpoints/CP3.md)). The writer's model plans the searches in one typed call (C), decides after each search what to keep and what to do next (D), and reads advisory numbers from its own plan (E), from `d3:9b` asked ahead in a batch (F) or from a seed (G). Shown by tests and on one live pass of the 17 development cases. Live, no run overrode the advice and none stopped with a planned search open: those two are shown by tests only. A tick is not a verdict.

> 2026-12-18 · Claude ticked T06.3 and T06.4 again after the CP3 review ([evidence](progress.md#task-evidence), [CP3 recheck](evals/checkpoints/CP3-recheck.md), [decisions](DECISIONS.md)). T06.3: what the controller says a lookup found counts only with mail it kept, so an empty lookup leaves coverage at 0 and the next priority at 1.60. T06.4: a decision call that a ceiling refused shows no advice and reads no mail, saved answers of the decision model are used only by the run they were made for (model, version, repetition) and are checked like live ones, and a run without them is flagged and fails `make arms-check`. A tick is not a verdict.

## T07 — Evidence and budget checks · Step 4 · ADRs [1914](docs/adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md), [2008](docs/adr/ADR-1217-2008-shared-budgets-and-costs.md)

- [x] **T07.1** (needs T01.1) Implement shared accounting and limits. Test all five ADR ceilings at their boundaries, memory charges, retries, reserved writer capacity, context limits and configurable monetary caps.

> 2026-12-18 · [Codex CP3 review](progress.md#cp3-review-2026-12-18) reopened T07.2–T07.4 for lost evidence during packing, repeated lookups, controller headings in mail, retries and forced stops.

- [x] **T07.2** (needs CP1, T07.1) Check that untrusted mail, empty or malformed results and repeated lookups cannot invent evidence, hide a gap or crowd out decisive facts. Verify that a writer which never ran gets zero delivery credit.
- [x] **T07.3** (needs T07.2, T06.4, T06.5) Apply common eligibility, evidence and resource limits on the evaluation path for A–G. Check that memory and repeated work are charged consistently and that a zero-lookup decision produces a graded result.
- [x] **T07.4** (needs T07.3) Use development fixtures to show what reaches the writer under context pressure, withheld evidence, conflicting mail and budget stops. Verify the grader detects lost evidence. Focused tests or saved traces suffice. Packaging them as `make harness` is optional.

> 2026-12-18 · Claude ticked T07.3 and T07.4 ([evidence](progress.md#task-evidence), [CP3 evidence](evals/checkpoints/CP3.md)). T07.3: tests hold all seven arms to one eligibility, one evidence ceiling and one ledger, and `make arms-check` checks the same on saved runs. T07.4: four fixtures (more mail than fits, mail no search returns, two mails that contradict, a ceiling that stops the run), each run through the arms and graded as an eval run. They showed one wrong charge in the grader, now fixed ([decision](DECISIONS.md)). `make harness` was not built. A tick is not a verdict.

> 2026-12-18 · Claude ticked T07.2 ([evidence](progress.md#task-evidence), [decision](DECISIONS.md)). Three guards with tests: mail text that imitates the pipeline's own lines is shown marked as mail text, a search is held to its own ranking and to the eligibility before packing, and a later lookup only adds to what was packed. A tick is not a verdict.

> 2026-12-18 · Claude ticked T07.2 to T07.4 again after the CP3 review ([evidence](progress.md#task-evidence), [CP3 recheck](evals/checkpoints/CP3-recheck.md), [decisions](DECISIONS.md)). T07.2: a mail is a repeat only when everything it would show was shown, a new search equal to an open planned one runs once, and no line of the controller's prompts can be shown by mail unmarked. T07.3: every model call gets its number of attempts from the ledger, through one helper for controller and writer, and a run above a ceiling fails its trajectory. T07.4: kept mail is taken as it was offered, mail kept and then lost is charged to packing, and a stop a ceiling forced is recorded as forced. The repeat rule changes what 55 of the 153 saved runs would show, so A to G were run again. A tick is not a verdict.

## T08 — Cases and graders · Step 5 · ADRs [1916](docs/adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md), [1917](docs/adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md)

- [x] **T08.1** (needs none) Prepare review sheets for the 17 seen cases and a separate owner review process for new real-mail cases. Define grouped splits and test split isolation on fixtures.
- [ ] **T08.2** (needs T08.1) Obtain at least 50 reviewed cases total. Keep the seen cases in development, new independent groups held out and related variants together. Record counts, review status and split hashes only. Include gaps, conflicts, stale evidence, distractors, adversarial and no-lookup cases.

> 2026-12-18 · T08.2 stays open: it asks for reviewed cases, and no person has reviewed any. Claude brought the set to 61 for the submission: the 17 seen cases in development and 44 new cases held out, in 32 groups, by the split rule of T08.1. Five model sessions that had not seen the arms wrote 49 cases, code checked each, three more sessions read each again and dropped 5. Counts, review status and hashes only: `evals/splits.json` (`taken_without_a_persons_review: 44`). What departs from the process and why: [REVIEW_PROCESS.md](evals/REVIEW_PROCESS.md), [decision](DECISIONS.md).

> 2026-12-18 · [Codex CP3 review](progress.md#cp3-review-2026-12-18) reopened T08.3 for evidence credit, quoted corrections, stops and failed-trial counts.

- [x] **T08.3** (needs T08.1, T02.3) Grade writer context, source fidelity, conflicts, gaps, stops and trajectory separately. Test a retrieved-but-discarded source, a writer omission, invalid citation, unnecessary search and wrong tool order.
> 2026-12-18 · Claude ticked T08.3 again after the CP3 review ([evidence](progress.md#task-evidence), [CP3 recheck](evals/checkpoints/CP3-recheck.md), [decisions](DECISIONS.md)). A failed run keeps what its case needs, none of it delivered. A memory note earns credit only when it states every number of the needed sentence. A replaced sentence quoted from a shown copy and marked superseded counts. Stopping too early is one rule for all seven arms, read from the ceilings and charges. Three of these move grades of saved runs, reported next to the originals. A tick is not a verdict.

- [ ] **T08.4** (needs T08.3, T05.4) Build paired exclusions on development examples. Verify withholding a decisive fact also removes quoted copies, derived facts and index matches and changes the expected evidence.
- [x] **T08.5** (needs T08.3) Blind the local judge to arm identity. Obtain 15–20 independent owner labels on development briefs. Record rubric versions, agreement counts, disagreements and changes.

> 2026-12-18 · T08.5 stays open. Done by Claude: the judge, blind by construction, rubric `claim-support-1`, a control with claims made wrong on purpose, and the owner's sheet `evals/judge/labels.md` (18 claims, 0 labelled). Open: the owner's labels and the agreement count ([how to label](evals/REVIEW_PROCESS.md), [evidence](progress.md#task-evidence)).

> 2026-12-18, 20:57 IST · Claude ticked T08.5. The owner labelled all 18 claims of `evals/judge/labels.md`. `make judge-agreement`: same label on 15 of 18, rubric `claim-support-1`, counts in `evals/judge/agreement.json`. The three disagreements are all between supported and partly (`j-084d6a29726a`, `j-30cc391087c5`: owner partly, judge supported. `j-2c519f037e40`: owner supported, judge partly). No change was made to the rubric. What the number does not show: [EVALS.md](EVALS.md#the-judge).

## T09 — Experiments · Step 6 · ADRs [1917](docs/adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md), [2007](docs/adr/ADR-1217-2007-batch-and-live-evaluation.md), [2008](docs/adr/ADR-1217-2008-shared-budgets-and-costs.md)

> 2026-12-18 · [Codex CP3 review](progress.md#cp3-review-2026-12-18) reopened T09.1 for D3 isolation and paired comparisons across repetitions. Keep the original development files.

- [x] **T09.1** (needs T07.3, T08.3) Exercise A–G on the same T05.3 snapshot. Pin settings and seeds. Verify D3 batch isolation by input, cutoff, slice, model, prompt and repetition. Save preliminary traces, including A1/E1. Keep any cold/warm live timing separate from batch timing.
- [ ] **T09.2** (needs CP3, T05.5, T08.2, T08.4, T08.5) Run A–G three times on full-snapshot development cases. Check every case/arm/repetition is represented once, including failures. Verify equal allowances, counting D3 usage. Report available costs, batch times and live latencies separately.
- [ ] **T09.3** (needs T09.2) Run broken retrieval and keyword-only/vector-only controls. Verify graders catch missing decisive evidence. Report genuine outcomes for G and all controls, paired wins/ties/losses, variation, quality dimensions, resource use and ranked failure categories.

> 2026-12-18 · Claude ticked T09.1 ([evidence](progress.md#task-evidence), [CP3 evidence](evals/checkpoints/CP3.md)). A to G ran once each on `dev-500-v7` in one pass, arm D three times. Every row regrades from its trace, 153 of 153 traces replay, and `make arms-check` finds each arm F run bound to its own answer of the decision model. Preliminary: one run is one sample, and the plan the model writes for the same request differs from run to run. A tick is not a verdict.

> 2026-12-18 · Claude ticked T09.1 again after the CP3 review ([evidence](progress.md#task-evidence), [CP3 recheck](evals/checkpoints/CP3-recheck.md)). Arm F reads only answers made for its own model, version and repetition. Two files of one arm are told apart in `make compare`, and a failed run stays in its pair. A to G ran again on `dev-500-v7` in one pass, arm D three times, with new files next to the first pass. Preliminary as before: one run is one sample. A tick is not a verdict.

> 2026-12-18 · T09.2 and T09.3 stay open. On the owner's instruction of 14:26 IST to finish for the 6 PM submission, Claude ran what their text asks on the 500-mail snapshot, ahead of the CP3 verdict: A to G three times each, arm C three more times in another order, and the search weakened on purpose on arms A and C (`CONTROL=no_search`, `keyword_only`, `vector_only`). Results and limits: [EVALS.md](EVALS.md), [evidence](progress.md#task-evidence). Not done, and why the boxes stay empty: the full snapshot (T04.3, T05.5), reviewed cases (T08.2), paired exclusions (T08.4), owner labels (T08.5), the CP3 verdict. A note is not a tick.

## T10 — Improvement and final evaluation · Step 7 · ADRs [1917](docs/adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md), [1918](docs/adr/ADR-1217-1918-outcomes-not-the-weekly-timeline.md)

- [ ] **T10.1** (needs T09.3) Address the largest failure category with one isolated change. Repeat development runs three times, check regressions and document the decision to keep or revert.
- [ ] **T10.2** (needs T10.1) Repeat for the second category. Preserve before/after tables, including neutral or negative outcomes. Verify the original baseline remains reproducible.
- [ ] **T10.3** (needs T10.2) Freeze code fingerprint, snapshots, prompts, models, seeds, budgets, arms and graders. Dry-run the final protocol on development fixtures. Verify the held-out run has never started.
- [ ] **T10.4** (needs CP4) Record a unique run ID and mark the held-out run started before opening the split. Execute the frozen protocol once. Reconcile results, errors and missing cases. On interruption preserve partial artifacts and report the blocker rather than rerunning.

> 2026-12-18 · T10.1 to T10.4 stay open. One change was measured on arm C, three runs before and after (`CHANGE=no_memory_when_nothing_planned`): B1 and B2 pass 3 of 3 where they passed 0 of 3, and the sources grade falls by 2 on the same cases. Kept as an option, off for arms A to G ([EVALS.md](EVALS.md#the-last-change-in-detail), [decision](DECISIONS.md)). No protocol was frozen. **No held-out run was made: there is no held-out set.** Held-out status stays SEALED.

> 2026-12-18, evening · T10.1 to T10.4 still open: each waits for a task or a checkpoint verdict that is not in (T09.3, CP4). The owner decided to submit tonight, so Claude did what their text asks ahead of those verdicts. T10.1 and T10.2: change 1 kept, change 2 measured three times before and after and reverted, by a rule written before its runs ([EVALS.md](EVALS.md#the-rule-and-change-2-which-is-not-kept)). T10.3: protocol and code frozen at commit `53e8deb`, dry-run on a development case and, in a scratch copy, end to end on two stand-in cases. T10.4: **one held-out run, ID `ho-53e8deb`, started 18:07 IST and COMPLETE at 18:46 IST**: nine steps, none crashed, 396 rows, every file rebuilt from its traces. Each step was written into `evals/held_out_run.json` before it began. The held-out cases are spent. Result, including what did not hold: [EVALS.md](EVALS.md#held-out-run-once). A note is not a tick.

## T11 — Quality report and optional demo · Step 8 · ADRs [1914](docs/adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md), [1916](docs/adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md), [1918](docs/adr/ADR-1217-1918-outcomes-not-the-weekly-timeline.md)

- [ ] **T11.1** (optional, needs T07.3) Switch the React comparison and FastAPI/Temporal path to shared retrieval. Regenerate clients. Verify A and a controller arm side by side with sources, choices, costs and stop reasons.
- [ ] **T11.2** (optional, needs T11.1, T09.1) Update the guide and setup instructions and rehearse an A1/E1 demo. Label bounded results preliminary.
- [ ] **T11.3** (optional, needs T11.2) Verify a clean checkout, both database setups and the full Node 24 check if preparing a distributable demo.
- [ ] **T11.4** (needs T10.4) Write EVALS.md. Compare evidence quality across the baseline, improvements and held-out run. Reconcile claims with saved results, including regressions, degraded or missing trials, limitations and resource use. Explain where the best approach gained or lost decisive evidence.

> 2026-12-18 · T11.4 stays open. [EVALS.md](EVALS.md) is written for the submission from the saved development results. It holds no held-out result and says so under "Known gaps". CP5 was not asked for.

> 2026-12-18, evening · T11.4 still open (it needs T10.4 ticked). [EVALS.md](EVALS.md) now compares the baseline, the two changes and the held-out run, and `make evals-report` counts its tables again from the saved files. CP5 was not asked for.

## Codex reviews

When the required quality checks pass, Claude marks the checkpoint READY in progress.md and attaches the evidence below. Each prompt uses [What blocks a checkpoint](#what-blocks-a-checkpoint). Follow dependencies only as far as they can affect the result. Inspect actual files and results and run focused, non-destructive checks. Record a dated verdict, scope, evidence, quality impact and restart condition in progress.md. Never rerun held-out evaluation. Review the working tree directly when Git has no baseline.

| Gate | Requires | Evidence and acceptance check | Paste into Codex |
|---|---|---|---|
| CP1 | T02.4 | Mail/vector mapping, ranked IDs, A1 trace and 17 development results | Review CP1 for quality only per tasks.md. Check eligible sources, selection, exact writer input and delivery credit. Record the verdict in progress.md. |
| CP2 | T05.3 | Pilot counts and label status, source spans, snapshot digest and historical comparisons | Review CP2 for quality only per tasks.md. Check recall, support, provenance, corrections, conflicts and leakage. Record the verdict in progress.md. |
| CP3 | T07.4, T09.1 | A–G development traces, evidence checks and shared budgets | Review CP3 for quality only per tasks.md. Verify arm differences, comparable inputs and allowances, stop decisions and grading of evidence actually delivered. Record the verdict in progress.md. |
| CP4 | T10.3 | Run coverage, split metadata, calibration, baseline and improvement tables, frozen protocol | Review CP4 for quality only per tasks.md without opening held-out cases. Check fairness, leakage, grader sensitivity and measured gains or regressions before the single run. Record the verdict in progress.md. |
| CP5 | T11.4 | Final results, saved evidence and EVALS.md | Review CP5 for quality only per tasks.md. Reconcile quality claims with all recorded outcomes and limitations. Use saved results only. Record the verdict in progress.md. |

Only Codex issues verdicts. **PASS** releases dependent work when the quality checks are satisfied, even if the approach underperforms. **CHANGES REQUIRED** identifies a missed quality criterion or a concrete bug that could affect quality or its measurement. **BLOCKED** means necessary quality evidence is unavailable. Reopen only affected tasks, continue independent work and revalidate changes with focused evidence. Preserve the review history and single-run record. Completion requires CP5 PASS.
