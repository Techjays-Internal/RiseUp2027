# Glossary

One line per term, in the sense these pages use it.

## The situation

| Term | Meaning |
|---|---|
| Trigger | The question, event or piece of data that starts a run |
| Goal | What the person wants to do with the trigger |
| Known context | What is already on the table, so it is not fetched again |
| Access scope | What this person is allowed to see |
| Budget | The limits on steps, time and cost for one run |

## The store (Problem 1)

| Term | Meaning |
|---|---|
| Record | A stored item as it arrived: an email, a thread, an attachment |
| Span | An exact, addressable piece of a record, such as one sentence |
| Layer | One level of the store: source evidence, context, typed claims, retrieval features |
| Episode | A stretch of related activity, often across several messages |
| Claim | A statement pulled out of the evidence, with its kind, label, validity and source |
| Claim kind | What sort of statement it is: commitment, request, decision, state |
| Label | How the claim is known: observed, stated or inferred |
| Observed | A fact about the record itself |
| Stated | Asserted by someone. The record proves it was said, not that it is true |
| Inferred | Derived by a model or a person from one or more records |
| Validity | The period during which a claim holds |
| Status | Where a claim is in its life: active, confirmed, superseded, expired, withdrawn |
| Supersede | To replace an earlier claim without deleting it |
| Provenance | What a derived item came from, what produced it, and when |
| Retrieval feature | Something that helps find a claim. Never shown as evidence |
| Anticipatory indexing | Tagging a claim at storage time with situations where it may matter |

## Gathering (Problem 2)

| Term | Meaning |
|---|---|
| Need | A kind of information that might matter for a trigger |
| Coverage | How well the items selected so far meet a need, from 0 to 1 |
| Candidate | An item that could be fetched |
| Value of information | Expected outcome if we look first, minus expected outcome if we act now |
| Marginal value | What one more item adds, given what is already selected |
| Risk penalty | A deduction for items likely to mislead: expired, superseded, only inferred |
| Cost | What fetching and reading an item takes in time, tokens and money |
| Score | Marginal value, minus risk, minus cost |
| Stopping rule | Stop when the best remaining score is zero or less, or the budget is spent |
| Hard exclusion | A limit that removes an item outright. Access is one. It is never traded against value |

## The run and its outputs

| Term | Meaning |
|---|---|
| Agent | The loop that reads the situation, gathers, decides when to stop, and writes the brief |
| Harness | The runtime around the agent: budgets, trace, access filter, safety checks |
| Evidence brief | What a run hands back: selected items with reasons, labels and sources, plus conflicts and gaps |
| Step trace | The record of every step in a run, with scores, tokens and latency |
| Domain profile | The per-domain configuration: triggers, needs, weights, claim kinds, risk rules |

## Measuring

| Term | Meaning |
|---|---|
| Baseline | A simpler system run on the same data for comparison |
| Hybrid search | Keyword and vector search combined |
| Reranking | Reordering search results with a second, more careful model |
| Critical-evidence recall | The share of items that mattered which made it into the brief |
| Source fidelity | Whether every item traces to a real span with the right label |
| Ablation | Removing one part to see whether it was doing any work |
