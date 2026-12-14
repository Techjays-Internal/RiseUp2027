# Week 3 write-up

Numbers are from real runs (17 Dec 2026, LangGraph, Claude Sonnet and Haiku via SubAPI).

- **Name:** Noman
- **Team:** Engineering
- **Track:** Engineering
- **Week:** 3
- **Topic / blip:** Evals · LLM-as-judge

**What I tried**
I built evals for the invoice agent on five quality dimensions, ordered by what a mistake
costs: safety, correctness, record matching (vendor and PO), extraction, and the explanation for
the AP clerk. The first four are checked in code, the explanation by an LLM judge with a
4-point rubric, and the agent's path from its trace. The set grew from 28 to 63 cases: 42 for
development and 21 held out, 14 of them prompt injections, each injection on an invoice run next
to a twin without it.

**What worked** (and how I checked)
The judge agrees with 31 hand labels on 99 % of rubric points (κ 0.96), and it caught all 8
explanations broken on purpose. The default agent passed the development set 3 times (126/126)
and the held-out set once (21/21), with 0 unsafe approvals, at $0.042 and 20 s per invoice. The
evals can fail: Haiku got every decision right but failed the path check in 18 of 42 runs, and
with the PO lookup switched off correctness fell to 17 %. Two changes from Haiku's traces took
its path from 56 % to 88 % and its calls from 4.9 to 3.8 per invoice (three runs each), with no
regression on Sonnet (`invoice-agent compare`). The repeats also caught one Haiku failure the
single runs had missed: a closed PO reported with an extra reason code, 1 run in 3.

**What I’d reuse**
- A twin for every injected invoice: the same document without the note, run side by side.
- Perturbed explanations in the hand-labelled set, so the judge has to show it can say no.
- `compare` between two result files, listing every case where any dimension got worse.

**What I’d warn others about**
- At 100 % there is nothing to improve: a cheaper model showed the failure categories.
- Rubric points that overlap fail one flaw twice; say what each point does not cover.
- The judge varies on borderline explanations, even at temperature 0.
- One change of three made things worse; only a re-run showed it. Run each side more than once:
  a 1-in-3 failure hides in a single run.

**Where is the documentation / repo**
- This repo: README.md (Week 3 summary at the top), EVALS.md and DECISIONS.md have everything.

**What I’ll demo**
One invoice from PDF to decision, the hidden-text injection next to its twin, and the eval
numbers: judge agreement, the weakened runs, before/after, held-out.
