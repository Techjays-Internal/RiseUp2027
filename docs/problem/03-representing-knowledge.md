# 03 Representing knowledge (Problem 1)

**In short.** A stored email is just text. Before anyone can judge what it
is worth, it has to become claims that say what kind of statement this is,
who made it, whether it still holds, and exactly where it came from.

## Why raw text is not enough

Take one sentence from an old email:

> "We can hold the current rates through the end of the year."

Stored as a chunk of text, it does not say:

- that this is a **commitment** and not small talk,
- **who** made it and **to whom**,
- **until when** it holds,
- whether a later email **changed** it,
- whether it was **said** by a person or **guessed** by a model.

Every one of those facts changes how much the sentence is worth for a new
trigger. If they are not captured when the record is stored, no later step
can recover them cheaply.

## Four layers

```mermaid
flowchart BT
    l1["Layer 1: Source evidence<br/>messages, threads, attachments, exact spans<br/>never edited"]
    l2["Layer 2: Context<br/>who, in which role, which thread,<br/>which episode, when"]
    l3["Layer 3: Typed claims<br/>commitment, request, decision, state<br/>with label, validity and status"]
    l4["Layer 4: Retrieval features<br/>entities, dates, claim type,<br/>validity, likely uses"]
    l1 --> l2 --> l3 --> l4
    l3 -. "points back to exact spans" .-> l1
    l4 -. "a finding aid, never the answer" .-> l3
```

| Layer | What it holds | Rule |
|---|---|---|
| 1. Source evidence | The records as they arrived, addressable down to a span of text | Never edited. Nothing interpreted lives here |
| 2. Context | The thread, the people and their roles, the episode a message belongs to, the timeline | Describes the situation, does not judge it |
| 3. Typed claims | Statements pulled out of the evidence, each with a kind, a label, a validity period and a status | Every claim points to the spans it came from |
| 4. Retrieval features | Things that make claims findable: entities, dates, claim type, situations where the claim might matter | Used to find claims. Never shown as evidence |

Layers are added **on top of** the raw records, not instead of them. A
recent comparison of memory systems for long conversations found that plain
retrieval over raw history ranked first in six of seven settings, and that
an accuracy gap remained even with complete access to the transformed
stores ([Bao et al., 2026](references.md#bao-2026)). The raw record stays
the ground truth.

## One sentence through the layers

| Layer | What is stored for the example |
|---|---|
| 1 | Message 4 of the "Renewal terms" thread, sentence 3, verbatim |
| 2 | Sent 12 June by our account lead to the client's buyer, during the renewal negotiation |
| 3 | Claim: *rates are fixed*. Kind: commitment. Made by: account lead. To: client. Valid: until 31 December. Label: stated. Status: active |
| 4 | Entities: the client, the rate card. Likely uses: quote revision, renewal, pricing question |

The names and dates are illustrative.

## Three labels

Every claim carries one of three labels. They answer the question "how do
we know this?"

| Label | Meaning | Example | What it supports |
|---|---|---|---|
| **Observed** | A fact about the record itself | "This email was sent on 12 June and contains this sentence" | Can be relied on |
| **Stated** | Someone asserted it. The record proves they said it, not that it is true | "The account lead said rates are fixed until year end" | Reliable as a statement, attributed to its speaker |
| **Inferred** | A model or a person derived it from one or more records | "This commitment is probably still active, because nothing later revokes it" | A hypothesis. Shown with what it was derived from |

The rule that follows: **an inferred claim is never shown as a fact.** A
sentence a model generated does not become true by being stored.

## Time: claims change, history does not

```mermaid
flowchart LR
    found(["Claim found<br/>in a record"]) --> active["Active"]
    active -- "a later record confirms it" --> confirmed["Confirmed"]
    active -- "a later record changes it" --> superseded["Superseded<br/>kept, linked to its replacement"]
    confirmed -- "a later record changes it" --> superseded
    active -- "its validity date passes" --> expired["Expired"]
    confirmed -- "its validity date passes" --> expired
    active -- "its author takes it back" --> withdrawn["Withdrawn"]
```

When a later email changes a delivery date, the old claim is not deleted or
rewritten. A new claim is added and the old one is marked superseded, with a
link between the two. This keeps the reasons for each belief, so that the
picture can be revised when its support changes. That is the core idea of
truth maintenance ([Doyle, 1979](references.md#doyle-1979)).

It also means the store can answer two different questions: "what is true
now?" and "what did we believe in March, and why?"

## Provenance: who derived what from what

Each derived item records three things, following the vocabulary of the W3C
provenance standard ([PROV-O](references.md#prov-o)):

| Recorded | Example |
|---|---|
| What it was derived from | Thread "Renewal terms", message 4, sentence 3 |
| What produced it | Claim extraction, with the model and prompt version |
| When | The extraction date |

Without this, a wrong claim cannot be traced, corrected or re-derived when
the extraction improves.

## Episodes stay, summaries point back

Memory research separates memory of specific events from general knowledge
drawn from them ([Tulving, 1972](references.md#tulving-1972)). The store
keeps both. A general statement ("this client always negotiates payment
terms") never replaces the events it was drawn from. It points back to them,
so a reader can check it.

## What Problem 2 needs from this

| Stored with the claim | How the gathering step uses it |
|---|---|
| Claim kind | Decides which need the claim can serve |
| Validity and status | Lowers the score of expired or superseded claims |
| Label | Inferred claims count for less than stated ones |
| Source spans | Become the citations in the brief |
| Supersession links | Let the brief show the old and the new side by side |
| Retrieval features | Find candidates that share no words with the trigger |

## What makes this hard

- **Not everything was written down.** A mailbox shows what people wrote,
  not everything they knew or intended. Intent can only be inferred, and
  must be labelled so.
- **Reliability falls as interpretation deepens.** Pulling out who said what
  is dependable. Judging why they said it is not.
- **Extraction pipelines exist, with a different aim.** Turning text into a
  graph of entities, relations and summaries with a model is practical
  ([Edge et al., 2024](references.md#edge-2024)). That work targets
  questions about a whole corpus. Our reading is that the scoring step needs
  more per claim: who asserted it, whether it still holds, and its label.
- **Mistakes here travel.** A commitment filed as small talk is invisible to
  everything downstream.
- **Access follows the source.** A claim derived from a restricted record is
  itself restricted.

Next: [04 Gathering by utility](04-gathering-by-utility.md)
