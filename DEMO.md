# DEMO.md: ten minutes

What to show, in order. Each step has its command, how long it takes
and one thing to say. The numbers are those of [EVALS.md](EVALS.md).

**Before you start.** `make db` running in its own terminal, Ollama
up, then `make evals-ready` (every line `ok`). One terminal at the
repo root, large font.

| Minute | Step |
|---|---|
| 0 to 2 | The product on one mail |
| 2 to 4 | The same mail through plain RAG: the hard part |
| 4 to 7 | The eval numbers |
| 7 to 9 | The evals fail when the agent is broken |
| 9 to 10 | What still fails |

## 1. The product on one mail (2 minutes)

The mail, case E1: a pipeline company writes that it will release
"35,679 Dth/d beginning July 1, non-recallable, through 4/1/07".
Earlier mail about the same contract says 35,465.

```bash
make agent ARM=C CASE=E1 SNAPSHOT=dev-500-v7      # about 12 seconds
```

Point at: the brief's evidence items, each with its source mail, and
under CONFLICTS the line that sets 35,679 against 35,465.

Say: "The agent does not answer the mail. It gathers what the person
answering must know first, and says where each fact comes from."

## 2. The same mail through plain RAG (2 minutes)

```bash
make agent ARM=A CASE=E1 SNAPSHOT=dev-500-v7      # about 8 seconds
```

Point at: the brief has sources, and no line about 35,465. Then show
why, from the saved runs:

```bash
make compare A=evals/results/20261218T080730Z.json \
             B=evals/results/20261218T081023Z.json | grep -A 3 "^E1"
```

```
E1   A FAIL  C PASS
       needed m-42b72cf6df
         A: not reached (found_not_shown)
         C: reached as mail text, used
```

Say: "Plain RAG found the mail and had no room to show it to the
writer. That is the most common way the baseline loses evidence: found
by search, cut when 2,000 tokens are packed. So the first thing the
evals measure is not the brief. It is whether the mail that matters
reached the writer."

If a live run comes out differently: one run of the local model is one
sample. `make compare` reads saved runs and prints the same every time.

## 3. The eval numbers (3 minutes)

```bash
make evals-report GROUP="held out"                # 1 second
```

Say, with the first table on screen:

- 61 real cases: 17 the arms were built on, 44 held out and run once.
- Six grades per run, by code: four of the brief (context, sources,
  conflicts, gaps), two of the path (stop, trajectory).
- Every arm ran three times. One number per run, so the spread shows.
- On held out the final configuration passes 29 to 31 of 44, plain
  RAG 26. It does not show the writer more of the needed evidence
  there (18 to 19 of 27 against 19). That gain was real on development
  and did not carry over, and the report leads with it.

Then the development table, for the arms that did not help:

```bash
make evals-report GROUP="as they are compared" | head -14
```

Say: "Letting the model decide after each search (arm D) lost ground.
Advice numbers (E, F, G) changed nothing, and the random numbers of G
did as well as the others. Both are reported as measured."

## 4. The evals fail when the agent is broken (2 minutes)

```bash
make evals-can-fail                               # about 80 seconds
```

While it runs, say: "This runs the baseline twice for real: as it is,
and with the search returning nothing. If the weakened run does not
score lower, the command fails."

Point at the two columns when they print: needed evidence shown to the
writer goes from 4 of 8 to 0 of 8, and the last line says `LOWER`.

Also say what it does not catch well: "With the writer's instructions
removed instead, only the sources grade moves. A fault in the writer
shows in fewer numbers than a fault in the search."

## 5. What still fails (1 minute)

- On held out: replaced facts pass 0 of 6 in every configuration, the
  plan still searches for 17 of 30 mails that need nothing, and a
  look-alike mail gets cited as evidence in two cases that plain RAG
  passes.
- Seven of the 17 development cases fail in every arm. Three needed
  mails are never found by any search (A2, H2, H4).
- The 44 held-out cases were written and second-read by models, not
  reviewed by a person. That review is the next thing to do.
- One change was kept and one was reverted, by a rule written before
  the second was measured.

Close: "The pipeline, the graders and every saved run rebuild from
their traces. `make reconcile` on any result file shows it."
