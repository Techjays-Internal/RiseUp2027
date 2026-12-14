# 07 Adapting to domains

**In short.** The loop stays the same in every domain. What changes is a
*domain profile*: which needs exist, what they weigh, and what kinds of
claims are pulled from the records. Email is built first. Two harder
domains show where this is meant to go.

## Fixed engine, pluggable profile

```mermaid
flowchart LR
    email["Email and work messages<br/>now"]
    eng["Engineering mentorship<br/>later"]
    coach["Coaching and mentorship<br/>later"]

    subgraph profile["Profile: set per domain"]
        direction TB
        p1["Trigger kinds"] ~~~ p2["Needs and their weights"] ~~~ p3["Claim kinds and extraction rules"] ~~~ p4["Risk rules and cost weights"]
    end

    subgraph engine["Engine: same for all"]
        direction TB
        e1["Layered store with labels and sources"] ~~~ e2["Gather loop: find, score, select, stop"] ~~~ e3["Evidence brief rules"] ~~~ e4["Budgets, access filter, trace"]
    end

    email -.-> profile
    eng -.-> profile
    coach -.-> profile
    profile --> engine
    engine --> out["Evidence brief"]
```

## What a domain profile contains

| Part | Question it answers | Email example |
|---|---|---|
| Trigger kinds | What can start a run? | An incoming message, a question, a new document |
| Needs and weights | What might matter, and how much does a miss cost? | Prior commitments (10), deadlines (7), account state (6) |
| Claim kinds | What is worth pulling out of a record? | Commitment, request, decision, state |
| Risk rules | What makes an item dangerous to use? | Expired, superseded, only inferred |
| Cost weights | What does a lookup cost here? | Tokens, latency, per-call price |

## Three domains side by side

| | Email and work messages | Engineering mentorship | Coaching and mentorship |
|---|---|---|---|
| Status | Built first | Later | Later |
| Example trigger | "Send the revised proposal by Friday" | "This team keeps missing delivery dates" | "My leadership team is not taking ownership" |
| Records | Mail threads, attachments | Project histories, decision records, reviews after incidents | Session notes with identifying details removed |
| Typical needs | Commitments, deadlines, account state | Ownership, decision delays, dependency bottlenecks | Clarify the goal, expose an untested assumption, name a tension, offer another view |
| What "useful" means | The reply is correct and breaks no promise | A past situation with the same shape, even on an unrelated stack | A question or a lens worth exploring, with a case where it did not hold |
| What it is not | A search for similar emails | A reusable fix | A diagnosis or a prescription |
| Hardest part | Finding the item that shares no words | Seeing structure beneath different technology | No single right answer, and strict privacy |

In the two later domains, the best match is rarely the case that looks most
alike. A project on a different stack can show the same ownership problem.
This is the same point made about email in
[02](02-why-similarity-falls-short.md), in a stronger form
([Gentner, 1983](references.md#gentner-1983);
[Smyth and Keane, 1998](references.md#smyth-keane-1998)).

## What changes as domains get more interpretive

Email is mostly about facts: a date, a price, a promise. Coaching is mostly
about judgment. Moving along that line changes four things.

| | Fact-heavy (email) | Judgment-heavy (coaching) |
|---|---|---|
| Typical claim | "Rates are fixed until year end" | "The reluctance to delegate may be about identity, not capability" |
| Dominant label | Stated | Inferred |
| Competing views | Rare, and usually one is superseded | Normal, and several stay valid together |
| Counterexamples | Occasional | First-class: every pattern carries the cases where it failed |
| How to judge the brief | Was the critical item found? | Did experts find it useful and fair to the sources? |

Two additions are expected for the judgment-heavy domains, and are **not**
part of the first build:

- **A fourth label, for patterns across cases.** A statement such as "in
  several cases X came with Y" needs the cases that support it, the cases
  that contradict it, and the conditions under which it may apply.
- **Stronger privacy rules.** Removing names does not make a history
  anonymous. A rare role or sequence of events can identify a person.

## The test of adaptability

The claim this project makes about adaptability is narrow and checkable:

> Moving to a new domain should need a new profile and new extraction rules
> for its claim kinds. It should not need a change to the loop.

If a second domain forces changes to the engine, the split between engine
and profile was drawn in the wrong place, and that is worth knowing.

Next: [08 Scope, success, risks](08-scope-success-risks.md)
