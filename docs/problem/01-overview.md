# 01 Overview

**In short.** Something new arrives. A large store of past records might
hold things that matter for it. The job is to bring in only what is worth
bringing in, and to show where each piece came from.

## The whole problem in one picture

```mermaid
flowchart LR
    trig["Trigger<br/>a question, an event,<br/>or a piece of data"]
    ctx["Goal, known context,<br/>access scope, budget"]
    rec[("Past records<br/>large and growing")]
    know["Layered knowledge<br/>claims with sources,<br/>labels and validity"]
    agent{{"Agent and harness<br/>gather what is worth it,<br/>then stop"}}
    brief["Evidence brief"]
    trace["Step trace"]
    user(["Person or downstream agent<br/>decides and acts"])

    rec -- "Problem 1" --> know
    trig --> agent
    ctx --> agent
    know -- "Problem 2" --> agent
    agent --> brief
    agent --> trace
    brief --> user
```

## What can start a run

The same problem shows up in three forms. The agent treats them the same
way: each one is a *trigger*.

| Trigger | Example | What the person needs |
|---|---|---|
| A question | "What delivery date did we commit to?" | The answer, and whether it was later changed |
| An event | A client email asks for a revised proposal | Whatever from the past constrains the reply |
| A piece of data | A revised rate card arrives | What it conflicts with in what is already stored |

## Two linked problems

The problem has two halves of equal weight.

**Problem 1: make sense of what is stored.** Raw records do not say which
sentences are commitments, who made them, or whether they still hold. Before
anything can be weighed, records have to be turned into claims that carry
their source, their kind and their validity.
See [03 Representing knowledge](03-representing-knowledge.md).

**Problem 2: decide what is worth gathering.** Given a trigger, most of the
store is irrelevant, and much of what looks relevant adds nothing. The agent
has to estimate what each candidate would add, weigh that against its cost,
and stop at the right moment.
See [04 Gathering by utility](04-gathering-by-utility.md).

## How the halves fit together

They happen at different times and feed each other. Problem 1 runs when a
record arrives. Problem 2 runs when a trigger arrives.

```mermaid
flowchart TB
    subgraph p1["Problem 1: storing"]
        direction LR
        r["New record"] --> e["Source evidence"] --> c["Context"] --> cl["Typed claims"] --> f["Retrieval features"]
    end
    subgraph p2["Problem 2: gathering"]
        direction LR
        t["Trigger and goal"] --> s["Read the situation"] --> ca["Find candidates"] --> sc["Score and select"] --> st["Stop when not worth it"] --> b["Evidence brief"]
    end
    p1 -- "what was stored is what can be gathered" --> p2
```

| Produced by Problem 1 | Used in Problem 2 for |
|---|---|
| Retrieval features | Finding candidates |
| Typed claims | Scoring and selecting |
| Source evidence | The citations in the brief |

- Problem 2 can only weigh what Problem 1 made distinguishable. If a promise
  and small talk are stored as the same kind of text, no scoring rule can
  tell them apart.
- Problem 1 only earns its cost through Problem 2. Structure that never
  changes what gets gathered is wasted work.

## What goes in and what comes out

| | Item | Meaning |
|---|---|---|
| In | Trigger | The question, event or data that starts the run |
| In | Goal | What the person is trying to do with it |
| In | Known context | What is already on the table, so it is not fetched again |
| In | Access scope | What this person is allowed to see |
| In | Budget | Limits on steps, time and cost |
| Out | Evidence brief | The selected items, why each matters, its source and label, plus conflicts and gaps. See [05](05-evidence-brief.md) |
| Out | Step trace | Every step of the run, with scores, tokens and latency |

## What this is not

- **Not a replacement for search.** Keyword and vector search stay, as ways
  to find candidates. This is a decision layer on top of them.
- **Not the final action.** The agent does not write the reply. It hands
  over the evidence, and a person or another agent acts.
- **Not a proven result.** That this beats ordinary retrieval is a
  hypothesis. [08](08-scope-success-risks.md) says how it will be tested.

Next: [02 Why similarity falls short](02-why-similarity-falls-short.md)
