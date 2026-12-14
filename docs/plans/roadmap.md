# Roadmap for the utility-controlled RAG experiment

Updated December 18, 2026. This proof of concept aims to maximize the
useful evidence that reaches the writer for each goal.

**Research question.** Under the same resource limits, which approach
delivers the most decisive, supported context, and where does a utility
controller help or hurt?

## How to prioritize work

Follow the [checkpoint rule](../../tasks.md#what-blocks-a-checkpoint).
For each development failure, locate the first loss of useful evidence.
Was the fact missing from memory, absent from the candidate list, dropped
during packing, ignored by the writer or misgraded? Prioritize changes
that recover the most important missing facts. Check for new noise,
unsupported claims, missed conflicts and unnecessary retrieval.

Review only quality and bugs with a concrete path to changing it or its
measurement. Keep the same source access, time cutoff and budgets across
arms. Report costs and latency separately. They matter to a checkpoint
when they change the evidence available or make the comparison unfair.
An accurately measured loss is a valid result.

Production readiness, availability, worker recovery, setup portability and
demo polish can wait. Use the simplest working local path that exercises
the experiment. Earlier engineering goals remain background for the demo.

## Starting point

The two historical agents run through the CLI and Temporal comparison
page. Keep them runnable. The local EmbeddingGemma index covers all 5,532
emails. The [original Arm A run](../../evals/checkpoints/CP1.md) delivered
the key sentence in 3 of 11 cases needing evidence. Compare improvements
against that result on matching inputs. See [progress.md](../../progress.md)
for the current checkpoint.

[December 5 results](../../DECISIONS.md) guide development. The baseline
passed 8/12, arithmetic selection 6/12 and guided selection 8/12 at about
twice the baseline tokens. In three of the four shared baseline and guided
failures the decisive mail never reached the model. In the storage probe
13 of 15 ordinary emails received medium or high usefulness ratings.
These cases have informed development and cannot establish generalization.

## Decisions

- [ADR-1217-1914: Utility is a controller on one RAG pipeline](../adr/ADR-1217-1914-utility-is-a-controller-on-one-rag-pipeline.md)
- [ADR-1217-1915: A producer stores records and compiled memory, and only the controller anticipates from it](../adr/ADR-1217-1915-producer-stores-records-and-compiled-memory.md)
- [ADR-1217-1916: A run is judged on the context it retrieved, not on a reply](../adr/ADR-1217-1916-judge-retrieved-context-not-a-reply.md)
- [ADR-1217-1917: From the decision-theory proposal, take the evaluation design only](../adr/ADR-1217-1917-take-the-evaluation-design-from-the-proposal.md)
- [ADR-1217-1918: Work to the exercise's outcomes, not its weekly timeline](../adr/ADR-1217-1918-outcomes-not-the-weekly-timeline.md)
- [ADR-1217-2005: PostgreSQL and pgvector for shared retrieval](../adr/ADR-1217-2005-postgres-and-pgvector.md)
- [ADR-1217-2006: D3 estimates initial needs and Gemma controls retrieval](../adr/ADR-1217-2006-decision-model-advice.md)
- [ADR-1217-2007: Batch D3 evaluation and measure live latency separately](../adr/ADR-1217-2007-batch-and-live-evaluation.md)
- [ADR-1217-2008: Shared resource ceilings and cost accounting](../adr/ADR-1217-2008-shared-budgets-and-costs.md)

## Milestones and acceptance criteria

**Execution order.** Start the extraction pilot in step 2 and case review
in step 5 alongside step 1. Ingest all 5,532 raw messages and their vectors
regardless of the compilation schedule. Only the LLM compilation pass and
work that depends on complete memory are subject to the Friday decision.

### 1. Establish the shared retrieval pipeline

Preserve the original results. Add migrations and resumable `make ingest`
for mailbox records and validated vectors. Use PostgreSQL full-text
search, pgvector cosine search and reciprocal rank fusion. Share the
retriever, packer and Gemma writer across arms. Record candidate IDs,
selected spans and the exact context delivered to the writer.

**Done when** an A1 trace and all 17 seen cases from `make evals ARM=A SET=all`
show what was eligible, retrieved, selected and delivered. Check that
each vector maps to the right mail and that rankings use eligible mail
only. Count evidence only when sent to the writer, even if the same
sentence appears in a quoted copy. Verify the citations against that input.

### 2. Validate memory and decide when to compile the full mailbox

Define filters before fields using ADR-1217-1915. Extract facts with
Gemma and preserve the original evidence. Review 20 messages covering
critical and ordinary mail, changes and contradictions. Label expected
claims before scoring extraction.

| Pilot check | Required result |
|---|---|
| Critical facts recovered | At least 80% |
| Extracted claims supported | At least 90% |
| Source references valid | 100% |
| Historical leakage | Zero |

Record examples, counts and failures. If a check fails, diagnose and
revise on development examples before repeating. Once the pilot passes,
benchmark 100 messages representative of mailbox lengths and thread sizes.
Record wall time including retries, throughput, tokens and failures.
Checkpoint by source hash and compiler version so completed work is reusable.

#### Decision point for Friday, December 18, 2026

**Status: decided 2026-12-17, 23:10 IST. Compile before Friday if CP2
passes by Friday 11:00 IST. Otherwise defer.**

**Rechecked 2026-12-18, 06:36 IST, after CP2 PASS: deferred to after
Friday 18:00 IST.** 11.4 hours were left, 5.4 after the 6 hour reserve.
The pass needs 4.3 hours, 6.5 with the margin, so it is tight, and the
rule for tight is to defer. The live arm runs also need the GPU to
themselves: a compile beside them would slow them against the
120 second ceiling. The 500 development mails are compiled. Nothing
before CP3 needs the rest.

| Measured or estimated | Value |
|---|---|
| Benchmark, compiler `gemma-claims-4` on `gemma4-e4b-8k` | 100 of 100 mails completed, 0 failed, 253.1 s wall, 2.53 s per mail, retries included |
| Mails still to read | 5,532 minus 120 already stored = 5,412 |
| Estimated reading time | 5,412 x 2.53 s = 13,692 s = 3.8 hours. 5.7 hours with a 50% margin for the linking pass, which is not yet timed at this size |
| Time to the cutoff | 18.8 hours at the time of the decision. 12.8 hours after a reserve of 6 hours for live checks and demo preparation |

The pass fits on GPU time with room to spare. What it waits for is the
review: the full pass may start only after CP2 passes (tasks.md T04.3).
A start by Friday 11:00 IST leaves 7 hours before the cutoff. If CP2 has
not passed by then, the pass is deferred and the reduced-scope sequence
below applies. Either way the 500-mail development subset is built first,
so no other work waits on this.

The rule this section applied: estimate remaining time from the measured
seconds per completed message multiplied by the remaining message count,
against the RiseUp cutoff of 6 PM IST on Friday, reserving time for live
checks and demo preparation.

| Benchmark outcome | Execution order |
|---|---|
| Full pass fits comfortably in the available window | Continue compilation automatically alongside independent work. Schedule live model checks separately to avoid GPU contention. |
| Full pass risks Friday's work or timing remains uncertain | Defer full compilation until after Friday. Follow the reduced-scope sequence below. |

**Before Friday's cutoff if deferred**

1. Use a fixed development subset of up to 500 emails for memory integration,
   starting with the pilot and benchmark records. Include the A1/E1 history.
   Keep the subset small enough to leave time for the remaining checks.
2. Complete steps 3–5. Run the mail-only baseline on the full mailbox and
   test the graders on development fixtures. Use remaining time for the
   demo once the quality comparison is ready.
3. Exercise A–G on the same bounded source snapshot for integration.
   Label these results preliminary and record the source IDs. Keep the
   held-out set sealed.

**After Friday if deferred**

Resume the remaining compilation from checkpoints once the quality checks
pass. Verify coverage of all 5,532 messages and replay the leakage checks.
Then complete steps 6–7 and finalize the report and demo in step 8.

**Integration passes when** B runs with the deterministic slice. Adding later mail
leaves historical slice order and eligible source IDs unchanged. Check
critical evidence groups against the actual writer input independently
of the generated brief. A1 and E1 must receive the same initial slice.

### 3. Add anticipation and controller advice

Implement arms C–G as defined in ADR-1217-1917. Gemma proposes needs
and lookups, records the evidence it retains and explains why it stops.
D3 supplies initial likelihoods only in F. Code updates coverage and
advisory priorities after observations. Keep the historical scorer frozen.

**Done when** traces distinguish fixed and adaptive plans and show each
lookup's purpose, predicted benefit where applicable, observed evidence,
remaining budget and exit reason. Verify A1 and E1 can investigate
different goals from the same starting knowledge.

### 4. Check evidence and budgets on the evaluation path

Apply ADR-1217-2008 to each evaluated arm. Check that repeated lookups,
memory use and context pressure cannot give an arm extra evidence or
silently displace a decisive fact. Treat mail as data. Check that empty
or malformed results leave a visible gap and that a stop without a lookup
can be graded.

**Done when** focused development checks show the evidence each arm
actually sent, the budget that governed it and how early stops affected
the score. A failed or degraded run stays in the comparison. A separate
fault simulator, Temporal recovery suite and `make harness` command are optional.

### 5. Build the evaluation set and graders

Start case review alongside ingestion. Retain the 12 golden and five
search-hard cases for development with review status recorded. Reach
at least 50 reviewed real-mail cases. Reserve new independent cases for
held-out evaluation. Keep related triggers and paired variants together.
Include missing, stale, conflicting, irrelevant and adversarial evidence
and cases requiring no lookup. Verify exclusions across every retrieval
and memory route for pairs with evidence withheld.

Measure critical context delivered, source fidelity, conflict handling,
honest gaps and appropriate retrieval and stopping. Report resources
separately. Extend code checks to tool order, repeated work, budgets
and temporal eligibility. Use a blinded local judge with a written rubric
for semantic judgments.

**Done when** the splits and answer keys are reviewed, code checks catch
known errors and judge agreement with 15–20 owner-labeled development
briefs is measured. Record disagreements and rubric revisions.

### 6. Establish the baseline

Begin the formal comparison only after full compilation and replay
verification. Run A–G three times each on development cases using the
same complete source snapshot. Pin models, prompts,
data versions, budgets and seeds. Batch D3 by repetition. Keep live timing
separate from batch measurements under ADR-1217-2007.

**Done when** the report shows per-dimension scores, variation, paired
wins/ties/losses and failure categories. Include calls, tokens, cost and
latency as supporting context where available.
Show that deliberately breaking retrieval hurts evidence-dependent cases.
Investigate insensitive checks. Publish the actual results of keyword-only,
vector-only and random-advice comparisons.

### 7. Improve and evaluate once on held-out cases

Address the two largest quality failure categories one change at a time.
Repeat development runs three times per change and inspect paired gains
and regressions. Choose the best supported configuration across the full
development comparison. Preserve all attempts, including negative results.
Freeze the protocol and configurations before opening the held-out set.

**Done when** each retained change has a before/after table and the
single held-out evaluation is recorded, including ties, regressions,
degraded runs and any advantage for plain RAG.

### 8. Explain the quality results

Write EVALS.md from saved results. Show which approach delivered the best
evidence, where the gains came from, where it regressed and how the
held-out results compare with the development runs. Report ties,
failures, label limitations and resource use.

**Done when** the quality claims and denominators reconcile with the
recorded trials. Keep preliminary and final results distinct.

**Optional demo.** Use A1 and E1 to show how the goal changes which facts
matter. The React comparison, Temporal integration, setup documentation,
clean checkout and second database setup can proceed independently of CP5.

## Human review

Review case labels, including the existing [search-hard sheet](../../evals/search_hard_review.md),
and the 20-message extraction reference set. Independently label 15–20
briefs for judge calibration. Step 2 determines the compilation schedule.
