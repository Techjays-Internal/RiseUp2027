# 04 Gathering by utility (Problem 2)

**In short.** For each thing the agent could fetch, ask: how much would
knowing it improve the outcome, given what is already known, and what does
it cost? Fetch the best one, update the picture, and stop when the next one
is not worth its cost.

## The idea in plain words

Looking something up is a decision, and it can be weighed like any other.

- If knowing it **could change what we do**, it has value.
- If we **already know it**, it has almost none.
- If it is **likely to mislead** (out of date, superseded, a guess), it can
  have negative value.
- Every lookup **costs** time, tokens and money.

Decision theory calls the first quantity the *value of information*: the
expected outcome if we look first, minus the expected outcome if we act now
([Russell and Norvig](references.md#russell-norvig)). Gather when that
value is higher than the cost. Otherwise act.

## The loop

```mermaid
flowchart TD
    trigger(["Trigger arrives"]) --> read["Read the situation<br/>one model call"]
    read --> needs["List the needs<br/>how likely each matters,<br/>what a miss would cost"]
    needs --> access["Remove everything the user may not see<br/>a hard exclusion, not a penalty"]
    access --> find["Find candidates<br/>filters, full text, vectors, links"]
    find --> score["Score each candidate<br/>value added, minus risk, minus cost<br/>arithmetic, no model call"]
    score --> worth{"Is the best one<br/>worth its cost?"}
    worth -- "Yes" --> take["Take it<br/>update what is covered"]
    take --> budget{"Budget left?"}
    budget -- "Yes, look again" --> find
    budget -- "No" --> brief
    worth -- "No" --> brief["Write the evidence brief<br/>one model call"]
    brief --> out(["Brief and trace"])
```

Looking again is not a repeat of the first search. An item just taken can
point to new places to look, such as the thread that later changed it.

## Step 1: turn the trigger into needs

A *need* is a kind of information that might matter for this trigger. For
email, an illustrative set:

| Need | Why it matters | Cost of missing it (illustrative) |
|---|---|---|
| Prior commitments | Avoid breaking a promise | 10 |
| Open requests and deadlines | Answer what was actually asked, on time | 7 |
| Project or account state | Avoid outdated or wrong claims | 6 |
| Relationship and tone | Fit the person and the history | 3 |
| General background | Helpful if nothing else is known | 1 |

The model reads the trigger **once** and estimates how likely each need is
to matter here. For "send the revised proposal", prior commitments are
likely to matter. For "thanks, see you Monday", nothing is.

## Step 2: score each candidate

The proposed score, in words: *for every need, how much is still uncovered,
times how likely this item is to cover it, weighted by how much the need
matters. Then subtract the risk and the cost.*

```text
value(m | S)  =  sum over needs i of   q_i * L_i * (1 - c_i(S)) * p_i(m)

score(m | S)  =  value(m | S)  -  R(m, S)  -  lambda * C(m)
```

| Symbol | Meaning |
|---|---|
| `m` | A candidate item |
| `S` | The items already selected |
| `q_i` | How likely need `i` matters for this trigger |
| `L_i` | The cost of leaving need `i` unmet |
| `c_i(S)` | How well `S` already covers need `i`, from 0 to 1 |
| `p_i(m)` | How likely `m` gives trustworthy evidence for need `i` |
| `R(m, S)` | Risk penalty: expired, superseded, only inferred, or a poor fit |
| `C(m)` | Cost of fetching and reading `m` |
| `lambda` | Converts cost into the same units as value |

This is a proposed estimate, not a law. The true value of an item cannot be
known before reading it, so the score is a cheap stand-in built from what
[Problem 1](03-representing-knowledge.md) stored with each claim.

## Step 3: watch value fall as coverage rises

After taking an item, coverage of each need is updated:

```text
c_i(S + m)  =  1 - (1 - c_i(S)) * (1 - p_i(m))
```

A worked example for the proposal email, with made-up numbers. The need is
"prior commitments": `q = 0.8`, `L = 10`, starting coverage `c = 0.10`. Each
copy of the pricing commitment has `p = 0.9`. A lookup costs `0.7`.

| Candidate | Coverage before | Value | Minus cost | Decision | Coverage after |
|---|---|---|---|---|---|
| Pricing commitment | 0.10 | 0.8 x 10 x 0.90 x 0.9 = **6.48** | 5.78 | Take | 0.91 |
| A forwarded copy of it | 0.91 | 0.8 x 10 x 0.09 x 0.9 = **0.65** | -0.05 | Skip | 0.91 |

The copy is as similar to the trigger as the original, and worth a tenth as
much, because the need is already covered. Similarity cannot see that. The
score can.

## Step 4: stop

Stop when the best remaining candidate scores zero or less, or when the
budget is spent. For "thanks, see you Monday" that happens before the first
lookup. Gathering nothing is a correct result.

## The whole-set view

The real goal is not the best single item but the best **set** of items:

```text
S*  =  the set S that maximises   F(S | trigger, goal, known)  -  C(S)
       within the token, latency and access limits
```

`F` is the expected quality of the outcome given the evidence in `S`.
Searching every possible set is not feasible, so the loop above picks one
item at a time. That greedy approach has known guarantees when each added
item is worth less than the one before
([Golovin and Krause, 2010](references.md#golovin-krause-2010)). That
condition does not always hold here: two items can be useful only together,
or contradict each other.

## Where the numbers come from

| Number | Source | Status |
|---|---|---|
| The needs and `L_i` | The domain profile, written by a person | Hand-set first, to be checked against human judgment |
| `q_i` | One model call per trigger | Estimated |
| `p_i(m)`, `R` | Claim kind, validity, label and features from the store | Cheap to compute, needs calibration |
| `C(m)`, `lambda` | Measured cost, and a chosen exchange rate | Configured |

Numbers that are assumed and never checked are just opinions. Related work
defines a document's utility as its marginal benefit over what the model
already knows, and trains a reranker on that
([Qu et al., 2025](references.md#qu-2025)). Learning the weights from data
is a later step, not part of the first build.

## Why not ask a model about every candidate

The model is used where reading is needed: once to understand the
situation, once to write the brief. Scoring is arithmetic so that it is:

- **cheap**, so hundreds of candidates can be scored,
- **inspectable**, so every kept or skipped item has a number and a reason,
- **configurable**, so a domain changes weights and not code.

An agent that asks a model to judge every result is the baseline this is
measured against.

## Optional: tag claims with their future uses

When a claim is stored, it can be tagged with the situations where it would
matter. "Rates fixed until year end" gets tagged *quote revision*, *renewal*,
*pricing question*. A later email about a revised proposal then finds it
without sharing a word. This moves work to storage time, as predicting
likely queries at indexing time does
([Nogueira et al., 2019](references.md#nogueira-2019)). The tags are hints
for finding candidates. They are never evidence.

## Known limits

- **Missed candidates.** An item that no lookup route finds is never
  scored. No index can promise that what it missed was unimportant.
- **Wrong weights.** A badly set weight quietly hides a whole kind of
  evidence.
- **One at a time.** Picking item by item can miss a pair that only matters
  together.
- **Independence.** The coverage update assumes items are independent.
  Copies, and items that contradict each other, break that assumption.

Next: [05 Evidence brief](05-evidence-brief.md)
