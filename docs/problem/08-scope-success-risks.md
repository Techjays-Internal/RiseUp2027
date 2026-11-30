# 08 Scope, success, risks

**In short.** Both halves of the problem are in scope, for email only, and
the result is an evidence brief. Success means measured against two
baselines on the same data. Nothing here is proven yet.

## Scope

```mermaid
flowchart LR
    subgraph inscope["In scope"]
        direction TB
        a1["Problem 1: layered store for email"] ~~~ a2["Problem 2: utility-driven gathering"] ~~~ a3["Evidence brief and step trace"] ~~~ a4["Comparison against two baselines"]
    end
    subgraph slice["Proposed first slice"]
        direction TB
        b1["Four claim kinds"] ~~~ b2["Three labels, plus supersession"] ~~~ b3["Five needs, hand-set weights"] ~~~ b4["A slice of Enron mail"]
    end
    subgraph outscope["Out of scope"]
        direction TB
        c1["Writing the reply"] ~~~ c2["Building other domains"] ~~~ c3["Learning the weights from data"] ~~~ c4["Recovering what nobody wrote down"]
    end
    inscope -- "start with" --> slice
    slice ~~~ outscope
```

### In scope

- Both problems, for the email and work-message domain.
- The evidence brief and the step trace as the two outputs.
- A comparison against two baselines on the same corpus and model.

### Proposed first slice

Treating representation as a full half of the problem is larger than three
weeks. This is a **proposal** for where to start, not a decision:

| Part | First slice |
|---|---|
| Claim kinds | Commitment, request with deadline, decision, state fact |
| Labels | Observed, stated, inferred |
| Time | Validity dates and supersession |
| Needs | The five in [04](04-gathering-by-utility.md), with hand-set weights |
| Corpus | A slice of the Enron email dataset: one person's mailbox, a few thousand messages |

### Out of scope

- Writing the reply or taking any action. It is used only as a test.
- Building the engineering or coaching domains. They are described in
  [07](07-adapting-to-domains.md) as targets.
- Learning weights from outcomes. Weights start hand-set.
- A full permissions model. Access is one filter, applied first.
- Recovering knowledge that was never written down.

## Hypotheses

Each one can turn out false.

| | Hypothesis |
|---|---|
| H1 | On the same corpus and model, utility-driven gathering finds more of the critical evidence than hybrid search with reranking, at similar or lower cost |
| H2 | It matches or beats an agent that asks a model to judge each result, with fewer model calls |
| H3 | Typed claims with validity and labels give better results than the same scoring applied to raw text chunks |

H3 tests whether Problem 1 earns its cost. If it fails, the layered store is
not worth building in this form.

## How it will be measured

```mermaid
flowchart LR
    given[("Same email corpus,<br/>split by date.<br/>Same model.")]
    A["Baseline A<br/>hybrid search with reranking"]
    B["Baseline B<br/>tool-using agent,<br/>a model judges each result"]
    C["This project<br/>layered store plus utility scoring"]
    D["Ablation<br/>utility scoring on raw chunks"]
    measures["Same measures for all four"]

    given --> A & B & C & D
    A & B & C & D --> measures
```

| Measure | Question | Example it comes from |
|---|---|---|
| Critical-evidence recall | Did the brief contain the items that mattered? | The old pricing commitment |
| Source fidelity | Does every item trace to a real span, with the right label? | All |
| Conflict handling | Are current and superseded items both shown, correctly marked? | The two delivery dates |
| Gap honesty | When the answer is not in the store, does the brief say so? | The indemnity question |
| Stop behaviour | Does it gather nothing when nothing is needed? | "Thanks, see you Monday" |
| Cost | Model calls, tokens and latency per run | All |

**Split by date.** Test triggers come after the records they are tested
against. Otherwise the system is graded on information from the future.

**Critical items need labels.** A public corpus does not say which past
email was the critical one for a given trigger. Those labels have to be
written by hand, and that is real work.

## A caution about baselines

A recent comparison of memory systems found that a plain baseline (dense
retrieval and reranking over raw history) ranked first among the compared
systems in six of seven settings
([Bao et al., 2026](references.md#bao-2026)). Two consequences:

- Baseline A must be a strong, well-tuned version. Beating a weak one
  proves nothing.
- Raw records must stay available. The layers in
  [03](03-representing-knowledge.md) sit on top of them.

## Known risks

| Risk | What it would look like | First response |
|---|---|---|
| Missed candidates | The critical item is never found, so never scored | Several lookup routes, and forced lookups for the costliest needs |
| Wrong weights | A whole kind of evidence is quietly ignored | Check weights against hand-labelled cases |
| Extraction errors | A commitment is filed as small talk | Measure extraction separately from gathering |
| Evidence that only matters together | Two items are skipped that jointly change the answer | Note the cases, and consider scoring pairs |
| Labels lose meaning | "Inferred" is applied to nearly everything | Check label agreement on a hand-labelled sample |
| Scope | Two core problems in three weeks | Hold to the first slice |
| No gain | Baseline A wins | Report it. That is a valid result |

## Open questions

1. Where does an episode start and end in a mail thread?
2. How should a risk penalty trade off against value: subtract, or exclude?
3. How many hand-labelled triggers are enough to trust the measures?
4. Should conflicting items raise each other's value, since seeing both
   matters?
5. What is the smallest second domain that would really test adaptability?

Next: [Glossary](glossary.md) and [References](references.md)
