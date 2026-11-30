# Decisions

## 2026-12-03: Problem choice
**Decision:** Upstream Change Impact Agent.
**Why:** a real, repeated engineering pain (external API, model, library and regulation
changes silently breaking some of many client projects), wide (any change type, any stack),
and it needs real judgement rather than keyword matching. Before choosing I checked
hackathon platforms, startup idea lists, research papers and developer forums. Existing tools
cover single pieces (changelog monitors, dependency scanners, AI model-name scanners); none
connects a written notice to its real impact across projects.
**Rejected:** a text-to-SQL agent (crowded, small), production debugging (overlaps a
colleague's project), a multi-codebase release coordinator (too close to production work).

## 2026-12-04: Tools find facts, the model judges
**Decision:** searching, dependency reading and file reading are plain Python tools; the model
is used only to understand the notice and judge impact.
**Why:** deterministic steps are free, fast and testable; the model is spent only where
judgement is needed. Projects with zero search hits get NOT_AFFECTED without a model call.
**Trade-off:** a project that references the changed thing in a way none of the search terms
match would be missed. Mitigation planned in Week 2: a second search pass with terms
suggested by the judge.

## 2026-12-04: The judge never sees the raw notice
**Decision:** only `parse_notice` reads the raw text. Later steps get the validated `Notice`
object, and suspicious instructions are removed before judging. A regex screen also runs
before the model.
**Why:** defence in depth against prompt injection in external text. Verified by the
poisoned-notice cases (inj-01 to inj-06 all pass).

## 2026-12-04: NEEDS_REVIEW instead of guessing
**Decision:** when the evidence cannot settle the question (a value from an empty env var,
or the step budget runs out), the verdict is NEEDS_REVIEW.
**Why:** a wrong "not affected" is the most expensive error; a human question is cheap.

## 2026-12-04: Model access through subAPI
**Decision:** use Arjun's subAPI (local OpenAI-compatible gateway in front of the Claude Code
CLI). All model settings live in `.env`, so a model swap is a config change.
**Learned on Windows:** subAPI could not launch `claude.cmd`; pointing `SUBAPI_CLAUDE_BIN` at
`claude.exe` fixed it. Tool calling through subAPI is emulated, so both agents use a JSON
reply protocol validated by Pydantic instead of native tool calling.

## 2026-12-04: Raw loop first. What was tedious to hand-roll
Building `cia/raw_loop.py` without a framework meant writing by hand:
- the message history and a JSON action protocol (tool call vs final answer);
- loop detection (same tool with same arguments) and a hard step limit;
- re-asking the model when its JSON or verdicts are invalid;
- truncating large tool results to protect the context;
- no natural place for parallelism or a human checkpoint.
The single growing conversation is also expensive: every step resends the whole history.

## 2026-12-04: Framework: LangGraph
**Shortlist:** LangGraph, Pydantic AI, plain Python (raw loop).
**Compared:** raw loop vs LangGraph on the same eval cases (first 20 cases):

| | Raw loop | LangGraph |
|---|---|---|
| Accuracy | 20/20 | 20/20 |
| Model calls per run | 12.0 | 4.7 |
| Tokens per run | 52.9k | 17.5k |
| Time per run | 64.2 s | 18.9 s |

**Why LangGraph:** the problem is a workflow with fixed stages (parse, scan, judge, plan),
conditional routing (stop if the notice can't be parsed), per-project fan-out, and, in Week 2,
human approval and review points. LangGraph models exactly that: explicit nodes and state,
conditional edges, and built-in interrupts and checkpointing for the human-in-the-loop steps.
Splitting the work into small focused calls cut tokens about 3x and time about 3.4x at equal
accuracy.
**Pydantic AI spike (added the same day):** the per-project judge step rebuilt in Pydantic AI
2.78 (`spikes/pydantic_ai_spike.py`, own venv, result in `spikes/pydantic_ai_spike_result.json`).
Same model, tools and parsed notice as the LangGraph demo run, on two projects with opposite
answers:

| Project (expected) | Pydantic AI | LangGraph |
|---|---|---|
| food-app (AFFECTED) | correct, 2 calls, 9.2k tokens, 13.3 s | correct, 1 call, 4.4k tokens, 6.5 s |
| booking-app (NOT_AFFECTED) | correct, 2 calls, 13.5k tokens, 21.0 s | correct, 1 call, 4.2k tokens, 5.8 s |

Both are accurate. Pydantic AI was pleasant: typed output from a Pydantic model, tools from
plain functions, built-in usage limits, and its tool calling worked through subAPI's emulation.
It cost 2-3x more tokens because the model fetches files through tool calls, each resending the
conversation, while our LangGraph design fetches facts with deterministic code first and asks
the model once. That difference is partly design, not only framework: Pydantic AI could also
pre-fetch. The deciding reason stays the shape of the problem: fixed stages, per-project
fan-out and (Week 2) human approval checkpoints with saved state, which LangGraph provides
directly. Spike is 2 projects, 1 run each: a signal, not a benchmark.

## 2026-12-04: Proving the evals can fail
**Decision:** add a weakened `keyword` agent (any search hit = AFFECTED).
**Result:** 25/36 with 9 false alarms, failing exactly on the planted traps (comment mention,
`3.5` vs `3`, unmet debug condition, allowed logging, SDK version). The full agent scores
36/36. So the eval suite does detect a worse agent, and it shows what the AI judgement adds.

## 2026-12-04: When everything passed, make the evals harder
After the first 20/20, the set was too easy to tell agents apart. I added cases that need
reasoning, not matching: an SDK-version condition (`Charge.create` on SDK 2.9 vs 3.2), a
security advisory that applies only with `debug=True`, a regulation with no keyword to match,
and a disguised injection written as ordinary text (the regex screen misses it; the model's
security rules caught it). The agent still scores 36/36, stable across 3 runs.

## 2026-12-04: QA pass on the agent itself
Ran negative tests like a tester would: missing file, empty notice, irrelevant notice, model
server down, unknown eval case. Found and fixed 2 crash bugs (a raw traceback on a missing
file, and division by zero on an unknown case id). All 5 are now automated in `tests/`
(26 tests at that point, no model calls). An irrelevant notice (a cafeteria menu) is handled in a
single model call with no false alarms.

## 2026-12-04: Reflection on Week 1
- **What the framework made easy:** clear stages, typed state, conditional routing, and
  parallel judging without hand-written message plumbing. It also made the cost structure
  obvious: small focused prompts instead of one ever-growing conversation.
- **What got in the way:** subAPI's tool calling is marked experimental, so instead of
  LangGraph's prebuilt tool-calling agent we kept our own JSON protocol, validated by Pydantic
  (the Pydantic AI spike later showed the emulation does work for simple cases). State and
  node wiring add some boilerplate for a pipeline this small.
- **Biggest lesson:** the hard cases are not about finding the word. They are about what the
  code means (rupees vs paise, a value built in another file, a condition like
  `debug=True`). That is where the model earns its cost.

## 2026-12-04: Retry brief gateway errors
**What happened:** in a demo run, subAPI failed to start the Claude CLI for about 2 seconds
(`503 cli_unavailable`, then `500 internal_error`, each in ~30 ms). Four projects came back
NEEDS_REVIEW with "Model error, needs a human". The agent did the safe thing (no crash, no
guess), but the run was wasted.
**Decision:** `cia/llm.py` now retries gateway 5xx errors after 2, 5 and 10 seconds, and logs
each retry in the trace. Client errors (4xx) are not retried. If all retries fail, the
project still falls back to NEEDS_REVIEW. Covered by `tests/test_llm_retry.py` (fake gateway,
no model calls).
**Lesson:** a local gateway in front of a CLI has failure modes a hosted API does not;
the harness needs retries, not just a safe fallback.

## 2026-12-04: Negative scenarios with a fake model (zero tokens)
**Decision:** test failure behaviour with a scripted fake model and synthetic messy data,
not with real model runs. 24 scenarios in `tests/test_scenarios.py`, under 7 s, no tokens.
**Gaps found and fixed:**
- A vague notice with no search terms gave every project a false "all clear" (the worst
  error for this product). Now it stops and asks a human.
- Search terms like `"a"` or blanks would match every file. Terms under 3 characters,
  blanks and duplicates are dropped.
- The judge could cite a file or line that does not exist, or say AFFECTED with no
  evidence, and it was accepted. Evidence is now checked against the real files. The model
  can correct it within its step budget, otherwise NEEDS_REVIEW.
- Notices saved as UTF-16 (Notepad) or Windows ANSI crashed the run. Now read correctly.
  Binary files and notices over 50 KB are rejected before any model call (protects tokens).
- An empty projects folder now gives a clear error instead of an empty report.
**Checked for free that the fix does not hurt accuracy:** the evidence check was replayed over
all 226 real verdicts saved in traces and eval results: 0 rejected.

## 2026-12-04: Same safety checks for the raw-loop baseline
12 more fake-model scenarios (`tests/test_scenarios_more.py`, zero tokens) found 3 gaps in
the raw loop's final answer: a project the model forgot simply vanished from the report (a
hidden "all clear"), a verdict for a made-up project was accepted, and made-up evidence was
accepted. The final answer is now checked: unknown projects dropped, duplicates keep the most
cautious verdict, unverifiable evidence becomes NEEDS_REVIEW, and every missing project is
added as NEEDS_REVIEW. Also confirmed: notices in Tamil and Hindi are read intact, hidden
comments are flagged in any language, and a notice with two unrelated changes reaches the
judge for both. 65 tests in total, under 7 s.
**Known gap:** a plain-text injection written in another language is not caught by the
regex screen; only the model's security rules stand in the way. Week 2: test this with the
real model.
