# Week 2 write-up

Numbers are from real runs (7 Dec 2026, LangGraph, Claude Sonnet via SubAPI).

- **Name:** Noman
- **Team:** Engineering
- **Track:** Engineering
- **Week:** 2
- **Topic / blip:** Agent harness · LangGraph

**What I tried**
I wrapped the week 1 invoice agent in a harness. It has schema checks, timeouts and retries,
and a safe stop when a tool stays down. Its state is saved, so a failed run can resume. It
also has a loop guard, a spend cap per run, and a person's confirmation before anything goes
into the payment queue. I grew the golden set from 15 to 28 cases, including prompt injection.

**What worked** (and how I checked)
28 cases, run twice: 56/56, with the vendor and PO right every time. Each invoice cost about
$0.045 (estimated) and took 3.2 model calls and about 15 s. I checked this with the pass/fail
eval, which now also scores the vendor and PO. I injected 8 tool faults by hand: 1 was
recovered by a retry, and 7 held with SYSTEM_ERROR, none guessed. 9 of 9 prompt-injection runs
followed the policy.

**What I’d reuse**
- Sorting every signal in the traces, not only failures (`invoice-agent failures`).
- A fault switch on the tools, to test failure paths with the real model.
- Keeping the payment outside the model: a LangGraph interrupt, a person confirms, and the
  queue takes each invoice once.

**What I’d warn others about**
- A passing run can still be wrong: 45 of 45 passed, and one approval had no PO.
- A hanging tool is the expensive failure (84 s instead of 14 s).
- A spend cap checked before each call can be passed by one call (stopped at $0.0287 on a
  $0.02 cap).
- Costs via SubAPI are estimates: it sends no bill and adds its own tokens.

**Where is the documentation / repo**
- This repo: README.md (Week 2 summary at the top) and DECISIONS.md have everything.

**What I’ll demo**
Recorded real runs: a passing run that was wrong, injected tool faults, a resumed run, the
spend cap, confirm before paying, and prompt injection.
