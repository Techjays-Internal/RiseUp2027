# 05 Evidence brief

**In short.** A run does not answer the email or make the decision. It
hands back a short brief: what it found, why each item matters, where each
came from, what conflicts, and what is missing.

## What is in a brief

```mermaid
flowchart TB
    subgraph brief["Evidence brief"]
        direction TB
        sit["Situation as understood<br/>trigger, goal, needs"]
        items["Evidence items, most valuable first<br/>claim, why it matters, label, status, source"]
        conf["Conflicts and superseded items<br/>shown side by side"]
        gaps["Gaps<br/>what was looked for and not found"]
        unc["Still uncertain<br/>what the evidence does not settle"]
        run["Run facts<br/>cost, steps, why it stopped"]
        sit --> items --> conf --> gaps --> unc --> run
    end
    store[("Source spans<br/>in the store")]
    items -. "every item links to" .-> store
```

## A sample

For the trigger *"Can you send across the revised proposal before Friday?"*
(all content illustrative):

```text
SITUATION
  A client asks for the revised proposal by Friday.
  Goal: reply accurately without breaking earlier commitments.

EVIDENCE
  1. Rates are fixed until 31 December.
     Why it matters: the revised proposal must not raise prices before then.
     Label: stated (by our account lead, to the client)
     Status: active
     Source: thread "Renewal terms", message 4, 12 June

  2. The latest proposal sent is version 3, dated 2 November.
     Why it matters: "revised" means a change to version 3.
     Label: observed
     Source: thread "Proposal v3", message 1, attachment

  3. Delivery was moved from March to April.
     Why it matters: the proposal's timeline must use the new date.
     Label: stated (by our project lead)
     Status: active. Supersedes the March date (same thread, message 2).
     Source: thread "Schedule update", message 6, 20 October

CONFLICTS
  None between active items.

GAPS
  No record of what the client wants changed in the revision.

STILL UNCERTAIN
  Whether the fixed rates cover the new scope. This is inferred to be
  likely, since nothing in the store limits them. Not confirmed.

RUN
  3 items taken, 14 scored and skipped. 2 model calls.
  Stopped: the best remaining item was not worth its cost.
```

Note what is absent: the dozen earlier "please send the proposal" emails.
They were found, scored and skipped.

## Rules a brief must obey

| Rule | Why |
|---|---|
| Every item links to a source span | So the reader can check it |
| Every item shows its label | So a statement is not mistaken for a fact |
| Nothing inferred is written as fact | A model's guess stays a guess |
| Conflicts are shown, not settled silently | The reader decides which holds |
| Superseded items appear with their replacement | So the old version is not used by mistake |
| Gaps are named | Silence would look like "nothing relevant exists" |
| Every item says why it matters | An item with no reason should not be there |
| Nothing the user may not see appears | Access is a hard limit |
| No reply, no advice | The brief informs. A person or another agent acts |

## Why a brief and not the reply itself

- **It keeps two questions apart.** "Did we find the right evidence?" and
  "Did we write a good reply?" are different skills. Mixing them hides which
  one failed.
- **It keeps the person in charge.** The reader sees the evidence and makes
  the call.
- **It is reusable.** The same brief can feed a person, a drafting agent or
  a checklist.

Writing the reply is still useful as a test: give the brief to a fixed
drafting step and see whether the draft is correct. That is a way of
measuring the brief, not part of the product.

## Brief and trace

| | Evidence brief | Step trace |
|---|---|---|
| For | The person who has to act | The developer and the evaluator |
| Holds | The selected evidence | Every step: model calls, tool calls, results, scores, tokens, latency |
| Answers | "What do I need to know?" | "Why did the run do what it did?" |

Next: [06 Agent and harness](06-agent-and-harness.md)
