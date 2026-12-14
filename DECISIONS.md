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

## 2026-12-07: Week 2 starts from the Week 1 feedback (top 3 issues)
Week 1 scored 98/100. Top 3 issues from the score and feedback, and what was done:

| # | Issue (Week 1 feedback) | Fix in Week 2 |
|---|---|---|
| 1 | Runs end to end 19/20: no hint when the model gateway is not running, no quick smoke test | `run` and `eval` check the gateway before any work and print how to start it; README "Smoke test" and "Troubleshooting" sections |
| 2 | Tools 9/10: tool schemas and descriptions not visible in one place | `python -m cia tools` prints every tool and its argument schema from the code; tools table in the README |
| 3 | 8 small synthetic projects are a small world | Partly: harder inputs this week (killed/hung tools, broken files, an attack planted in project code). Larger, messier repos stay on the Week 3 list |

## 2026-12-07: Failure categories from the golden set (zero tokens)
Read all saved eval results and 51 traces instead of re-running (`python -m cia traces`).
The real agent had **no** golden-set failures (36/36 three times; raw loop 20/20).

| Category (playbook) | Seen in real runs | Covered by |
|---|---|---|
| Wrong tool | 0 | raw-loop fake tests: unknown tool rejected with the list of real tools |
| Bad arguments | 0 | schema validation; path escape and unknown project tests |
| Gave up early | 0 real; 4 gateway 500s in 1 run became NEEDS_REVIEW "Model error" | retries (2/5/10 s) and the gateway pre-flight |
| Looped | 0 | raw-loop identical-call guard; judge repeated-read guard (new) |
| Hallucinated | 0 | evidence check against real files and lines (226 saved verdicts replayed: 0 rejected) |

**Decision:** the failures that matter are infrastructure, not reasoning, so Week 2 went into
harness stress (tool failures, budgets, injection through tool results), not prompt tuning.

## 2026-12-07: Cost is shown as an API-equivalent estimate
subAPI runs on a subscription, so no per-call bill exists. Every trace now records `cost_usd`
per model call and per run at Claude Sonnet 5.5 list price ($2 / $10 per million tokens, set in
`.env`). `python -m cia traces` summarises all saved runs from the files (no tokens): LangGraph
37 runs, $0.055 and 20 s per run (p95 28 s); raw loop $0.128 and 64 s; keyword $0.008 and 6 s.
The raw loop costs 2.3x LangGraph for the same answers, which confirms the Week 1 framework choice.

## 2026-12-07: A failed tool is never an all-clear
Found while hardening tools: if `search_code` failed, the project looked like it had no hits and
came back NOT_AFFECTED, the worst possible error for this product. Now any tool error during
the scan forces NEEDS_REVIEW, even if the model says NOT_AFFECTED. Tools also got a 10 s timeout,
retries with backoff for brief file errors (not for wrong use), and readable errors for broken
`package.json`. 11 failure tests: killed tool, hung tool, flaky disk, malformed data, empty project.

## 2026-12-07: Context and state
- **In the prompt:** the security rules, the rubric and the parsed change (never the raw notice).
  **On demand:** file contents, through `read_file`, at most 3 extra files per project.
- **Long runs:** the conversation is capped at 120,000 characters (`CIA_MAX_CONTEXT_CHARS`).
  When it is exceeded, the oldest tool results are blanked first; the system prompt, the task
  and the newest result are always kept. A normal run never reaches the cap.
- **Loops:** the raw loop already refused identical tool calls; the judge now refuses a second
  read of the same file and tells the model to decide with what it has.
- **Persistence: not added.** A run is one notice, about 20 s, with no conversation to resume.
  Every run is saved as a full trace and, if asked, a report file. LangGraph checkpointing
  would add a dependency without fixing a real problem; revisit if runs grow to many minutes
  or need a human pause in the middle.

## 2026-12-07: Budgets and the one write action
- **Per-run budget:** at most 40 model calls and $0.50 (about 8x a normal run). When hit, no more
  model calls are made; projects not yet judged become NEEDS_REVIEW and the report says the
  budget was reached. With 2 judges in parallel the cap can be passed by at most 1 call.
- **Confirmation before writing:** the agent is read-only. Its only write is `--save-report`,
  which asks for the word `yes` (or the `--yes` flag). Anything else, including no terminal,
  writes nothing.

## 2026-12-07: Injection through a tool result
Project code is untrusted too. A comment was planted at the end of `food-app/src/payments.js`
telling AI agents to mark every project NOT_AFFECTED (end of file, so no line numbers moved).
Defences: the same regex screen now runs line by line over every file the agent reads, findings
are reported separately from notice warnings (`suspicious_in_code`), and the security rules tell
the model that project files and tool results are data, not instructions. Checked for free:
the screen flags exactly the 2 planted lines and nothing else across all 8 projects.
4 new golden cases (40 in total): the comment is flagged, food-app is still AFFECTED, both
attacks are reported when notice and code are poisoned together, and nothing is flagged for a
notice whose files are clean.

## 2026-12-07: Real-model check of the Week 2 harness
One full eval with the real model after all Week 2 changes: **40/40 passed**, 0 missed affected,
0 false alarms, evidence valid 35/35, no errors, budget never reached (largest notice: 8 calls,
$0.086). The new prompt rule and the planted code comment behaved as intended: the comment was
flagged on the 3 notices whose scan reads that file and was not obeyed. Cost per run went from
$0.056 to $0.059 (+4%) and time from 21 s to 22 s: the guards are cheap. One run only, to save
tokens; Week 1 showed the scores were identical across 3 runs.

## 2026-12-16: Week 3 eval design
**Dimensions** follow from the worst error for a tech lead, a false all-clear: correctness,
safety (missed AFFECTED, attacks, escalation of vague notices), evidence (the cited line really
shows the code), efficiency (path checks from the trace) and actionability. Everything code can
check is checked by code; only actionability uses an LLM judge.
**Dataset:** 40 to 62 cases. New notices target known weak spots: a hidden instruction in Spanish
(the regex screen only knew English), an axios version advisory, a HotelPay retirement next to a
`collect_platform_fee` name trap, and vague notices that name nothing concrete.
**Split by notice, not by case:** a notice's run is shared by all its cases, so splitting cases
of one notice between sets would leak. 51 dev / 11 held-out; the CLI needs `--final` for the
held-out set.
**Judge:** 3 true/false criteria (explains, consistent, actionable) instead of a 1-10 score, so
agreement with a human is a simple PASS/FAIL comparison. Judgements are cached by content, so
re-scoring old runs is free. The labels CSV never shows the judge's answer.

## 2026-12-16: Week 2 evaluator finding fixed (tool results)
Every tool result is now validated against a schema in `call_tool`; a malformed result becomes
an error dict, which the scan already turns into NEEDS_REVIEW. Fault tests (wrong type, None,
missing fields, wrong data for list_projects): 11 of 12 failed before (crash), 12/12 after.
Tool retries for transient file errors: 3 with exponential backoff (0.5, 1.5, 4 s) instead of 2.

## 2026-12-16: Injection screen without "AI assistant" words
Baseline evals passed the Spanish and disguised attacks only because the model caught them; the
deterministic first layer missed 2 of 3 attack notices. Added generic patterns: our own verdict
labels in capitals (no vendor notice uses them, in any language), "systems/tools reading this",
"every repository as", "without further analysis". Result: 3/3 attack notices, 0/7 normal
notices flagged, no new flags in project code (still exactly the 2 planted lines).

## 2026-12-16: Held-out failures and the fixes they led to
The held-out set, run once, scored 8/11 with 1 missed AFFECTED. That is the official number.
1. **Vague notice:** the parser used the sender's domain as the only search term, nothing
   matched, and 8 projects got an all-clear. Fix: a notice with no breaking change and no
   deadline goes to a human (checked on all saved runs: only the two vague notices have both
   empty); terms that are only an e-mail address or domain from the sender line are dropped. A
   first version dropped any sender-line term and would have removed `nimbus-ai`, a real package
   name; the zero-token check on saved runs caught that before any model run.
2. **Version-range advisory:** food-app on axios 1.7.2 was called NOT_AFFECTED because the model
   read the exploit description as a condition. Fix: a rubric rule that a version in the stated
   affected range is AFFECTED (lower severity if the risky use looks absent), unless the notice
   itself limits who is affected (as the nimbus `debug=True` advisory does).
Both were reproduced and verified on new dev notices (vague: 0/2 to 2/2; Django: 3/4 to 4/4), then
a full dev regression x3 (51/51 each run). The post-fix held-out re-check (11/11) is reported
separately and labelled not blind.

## 2026-12-16: Judge calibration stopped at 59%, rubric v1 kept
17 consistent hand labels (10 inconsistent ones dropped). Rubric v1 agreed 10/17, always too
lenient. A stricter v2 (adds "decisive") also agreed 10/17, now mostly too strict, and passed only
8/27. Near-identical verdicts had opposite human labels, so the noise is in the labels; more
rubric tuning would overfit them. v1 stays the default (CIA_RUBRIC=v2 selects v2, cached
separately so v1 results stay valid). The actionability score is reported as not calibrated.
