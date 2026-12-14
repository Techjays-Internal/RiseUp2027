# Docs

Start with the one-page problem statement in the
[project README](../README.md#problem). These pages break it down, one idea
per page. Each page opens with a two-line summary and a diagram, so you can
stop at any depth.

## Reading order

```mermaid
flowchart LR
    r["README<br/>one page"] --> o["01 Overview"]
    o --> w["02 Why similarity<br/>falls short"]
    w --> k["03 Representing<br/>knowledge"]
    w --> g["04 Gathering<br/>by utility"]
    k --> b["05 Evidence brief"]
    g --> b
    b --> h["06 Agent and<br/>harness"]
    h --> d["07 Adapting to<br/>domains"]
    d --> s["08 Scope, success,<br/>risks"]
```

Pages 03 and 04 are the two halves of the problem. They can be read in
either order.

## The pages

| Page | Read it to find out |
|---|---|
| [01 Overview](problem/01-overview.md) | What goes in, what comes out, and how the two halves fit together |
| [02 Why similarity falls short](problem/02-why-similarity-falls-short.md) | Why ordinary search misses the information that matters |
| [03 Representing knowledge](problem/03-representing-knowledge.md) | Problem 1: turning raw records into claims with sources, labels and validity |
| [04 Gathering by utility](problem/04-gathering-by-utility.md) | Problem 2: scoring what is worth fetching, and knowing when to stop |
| [05 Evidence brief](problem/05-evidence-brief.md) | What a run hands back, with a sample |
| [06 Agent and harness](problem/06-agent-and-harness.md) | Why this is an agent, and what the runtime around it must guarantee |
| [07 Adapting to domains](problem/07-adapting-to-domains.md) | What stays fixed and what is configured when the domain changes |
| [08 Scope, success, risks](problem/08-scope-success-risks.md) | What is in and out, how success is measured, what can go wrong |
| [Glossary](problem/glossary.md) | Every term, one line each |
| [References](problem/references.md) | The published work these pages build on |

## Where the plan and the decisions are

- [Roadmap](plans/roadmap.md): the steps from here, in the order they
  depend on each other.
- [`adr/`](adr/): one file per high-level decision.
- [The utility controller, explained](plans/controller-explained.html):
  the design in those ADRs on one page, with a case to step through. Open
  the file in a browser.

## What these pages are not

They frame the problem. They do not describe an architecture, a framework
choice or an eval suite. Those come later and are recorded in
[`DECISIONS.md`](../DECISIONS.md).
