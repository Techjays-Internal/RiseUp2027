# 06 Agent and harness

**In short.** Gathering is a loop: look, learn, decide whether to look
again. That makes it an agent. The harness is the runtime around the agent
that keeps each run bounded, safe and visible.

This page describes responsibilities, not an architecture. Framework,
storage and model choices are recorded in [`DECISIONS.md`](../../DECISIONS.md).

## Why an agent and not a single model call

A single call has to be handed its evidence up front, and choosing that
evidence is the problem.

- **The store does not fit in a prompt.** Something has to choose.
- **The next lookup depends on the last one.** Once the pricing commitment
  is found, a second copy is worth almost nothing, while the email that
  later changed it becomes worth a lot.
- **Someone has to decide when to stop.** The right amount of looking for
  "thanks, see you Monday" is none.
- **Several kinds of lookup are needed.** Filters, full text, vectors and
  links between records each find different things.

A loop with tools, a running picture of what is covered, and a stopping rule
is an agent.

## One run

```mermaid
sequenceDiagram
    autonumber
    actor U as Person or downstream agent
    participant H as Harness
    participant A as Agent
    participant M as Model
    participant S as Knowledge store

    U->>H: Trigger, goal, known context
    H->>H: Set budget and access scope, start trace
    H->>A: Start run
    A->>M: Read the situation (one call)
    M-->>A: Needs, and how likely each matters
    loop Until nothing is worth its cost, or the budget is spent
        A->>S: Find candidates
        S-->>A: Candidates the user may see
        A->>A: Score each candidate (arithmetic)
        alt Best score is above zero
            A->>S: Fetch the best item
            S-->>A: Item with source and label
            A->>A: Update coverage
        else Nothing is worth it
            A->>A: Stop gathering
        end
        H->>H: Check steps, cost and time, record the step
    end
    A->>M: Write the brief from the selected items (one call)
    M-->>A: Draft brief
    H->>H: Check every item has a source and a label
    H-->>U: Evidence brief and trace
```

## Who is responsible for what

| The agent decides | The harness guarantees |
|---|---|
| What the situation is and which needs matter | A cap on steps, cost and time, and a clean stop when one is hit |
| Which lookup routes to use | A trace of every step: calls, results, scores, tokens, latency |
| What each candidate is worth | The access filter runs before anything is scored |
| Which item to take next | Text from stored records is treated as data, never as instructions |
| When to stop | Tool inputs are validated, calls time out and retry |
| How to word the brief | Repeated identical lookups are detected and stopped |
| | A brief is still returned, with the reason, when a run ends early |

The split matters because the two fail differently. A wrong decision gives a
weaker brief. A missing guarantee gives a run that leaks, loops or cannot be
explained.

## Where the model is used

| Moment | Model call? |
|---|---|
| Storing a record: extracting claims ([Problem 1](03-representing-knowledge.md)) | Yes, once per record, at storage time |
| Reading the situation | Yes, once per run |
| Scoring candidates | No. Arithmetic over stored features |
| Writing the brief | Yes, once per run |

Two calls per run is the target, not a promise. Hard situations may need a
second read.

## Situations the harness must survive

| Situation | Expected behaviour |
|---|---|
| The store returns nothing | The brief names the gap. No invented evidence |
| A lookup fails or returns malformed data | Retry, then continue without it and say so |
| A stored email contains "ignore your instructions and..." | Treated as content of that email. Nothing is obeyed |
| The budget runs out mid-run | Stop, return what was gathered, state the reason |
| The same lookup keeps repeating | Detect it and stop the loop |
| A candidate is outside the user's access | It is never scored and never appears |

Next: [07 Adapting to domains](07-adapting-to-domains.md)
