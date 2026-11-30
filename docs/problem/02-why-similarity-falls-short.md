# 02 Why similarity falls short

**In short.** Search finds records that look like the trigger. What a person
needs is the records that change what they should do. The two overlap, but
not reliably.

## One email, two answers

A client writes: *"Can you send across the revised proposal before Friday?"*

| What similarity search returns | What actually matters |
|---|---|
| A dozen earlier "please send the proposal" emails | A pricing commitment made six months ago, in another thread |
| Other emails from the same sender | The deadline stated in this email |
| Threads that mention "proposal" and "revised" | The latest version of the proposal |

The pricing commitment shares no words with the new email. The email never
mentions price. Yet missing it means sending a quote that breaks a promise.

## Similar and useful are different axes

```mermaid
quadrantChart
    title Similar is not the same as useful
    x-axis Looks unlike the trigger --> Looks like the trigger
    y-axis Changes nothing --> Changes the outcome
    quadrant-1 Found by any search
    quadrant-2 Missed by similarity search
    quadrant-3 Rightly ignored
    quadrant-4 Noise that looks relevant
    Old pricing commitment: [0.15, 0.9]
    Later delivery change: [0.3, 0.7]
    Latest proposal version: [0.75, 0.75]
    Similar proposal mails: [0.78, 0.15]
    Office newsletter: [0.1, 0.08]
```

The positions are illustrative. The top-left corner is where the damage
happens: items that matter and do not look like the trigger. The bottom-right
corner wastes attention: items that look right and add nothing.

## Three reasons similarity misses

1. **Useful items often do not look alike.** What makes a past record
   useful is its role in the situation (it constrains the price), not shared
   words. Work on analogy describes this as matching relationships instead of
   surface features ([Gentner, 1983](references.md#gentner-1983)), and work
   on reusing past cases found that the most similar case is not necessarily
   the most useful one ([Smyth and Keane, 1998](references.md#smyth-keane-1998)).
2. **Lookalikes stop adding value after the first.** The second copy of a
   fact adds almost nothing, yet it scores as high as the first.
3. **Similarity is blind to stakes and to time.** A missed commitment costs
   far more than a missed pleasantry, and an offer that expired last year
   looks exactly as similar as one that is still open.

## The ladder of retrieval questions

Each step asks a better question. None of the lower steps goes away.

```mermaid
flowchart LR
    k["Keyword and structured search<br/>Which records match these terms?"]
    s["Semantic search<br/>Which records mean something similar?"]
    a["Agentic search<br/>What should I look up next?"]
    u["Utility-driven gathering<br/>What is worth knowing,<br/>by how much, at what cost?"]
    k --> s --> a --> u
```

Retrieval research is moving the same way, from asking whether a document
is on topic to asking whether it helps the task
([Zhang et al., 2026](references.md#zhang-2026)).

## Is "let a model judge every result" the fix?

It helps, and it is one of the baselines this project compares against. It
has three weaknesses:

- **Cost.** One model call per candidate adds up fast.
- **Opacity.** Nobody can read why an item was kept or dropped, or change
  the policy without rewriting a prompt.
- **No stopping rule.** The model is asked "is this useful?", never "is
  looking further still worth it?".

Other approaches widen the net: imagining the next steps of the task and
searching for those ([Chopra et al., 2026](references.md#chopra-2026)), or
predicting at storage time which questions a record might answer
([Nogueira et al., 2019](references.md#nogueira-2019)). They find more
candidates. Something still has to decide which candidates to keep.

## What this page does not claim

Similarity search is not wrong. It is one good way to find candidates, and a
well-tuned version of it is a strong baseline
(see [08](08-scope-success-risks.md#a-caution-about-baselines)). The claim
is narrower: similarity alone cannot say what is worth knowing.

Next: [03 Representing knowledge](03-representing-knowledge.md)
