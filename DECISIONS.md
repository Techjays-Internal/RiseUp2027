# DECISIONS.md

Dated choices and why.

## 2026-12-02: the agent gets no source
It has no access to `demo-app/` or `golden/`, so it cannot find planted bugs by reading code.

## 2026-12-02: framework shortlist
What this problem needs: a browser tool, structured output, hard limits, a trace of every step, and later a pause for human approval. And it had to run without an API key.

| Candidate | For | Against | Tried |
| --- | --- | --- | --- |
| Headless Claude Code | runs on the signed-in plan; MCP browser, schema output and usage figures built in | owns the loop; Claude models only | yes, it is what runs |
| LangGraph | explicit graph, pause and resume, any model | graph wiring; needs a model key for real runs | spike with a fake model |
| Deep Agents | sub-agents, files and approvals ready-made | needs a model key | no |

## 2026-12-02: runtime is headless Claude Code (`claude -p`), not Deep Agents
- **Options:** Deep Agents with an Anthropic API key; Deep Agents with Gemini; headless Claude Code.
- **Why:** no API key on hand; the subscription already covers `claude -p`; browser tools plug in over MCP.
- **Trade-offs:** Claude Code owns the loop, so limits are enforced from outside by reading its stream. Runs share the plan quota. A model swap is limited to Claude models without another key.
- **Not done:** Deep Agents was not trialled side by side; it needs a key we do not have.

## 2026-12-03: LangGraph spike, against plain TypeScript
`scripts/spike-langgraph.ts` runs the loop as a graph on Node 24, pauses for a human and resumes.
- **LangGraph gave:** pause/resume and checkpoints in a few lines, and a drawable graph.
- **It costs:** state reducers and graph wiring for what is a `for` loop; a resumed node runs again from its start.
- **Choice:** plain TypeScript for week 1 (two stages, nothing to resume). LangGraph is the candidate once there are more stages and a human approval step.

## 2026-12-03: a bug counts only with a test that fails 3 of 3
A timeout or a missing element is "unproven". Scoring then runs each proven test with no bugs and with each bug alone, which needs no model and no keyword matching.

## 2026-12-03: generated tests run in an OS sandbox
- **First try:** a text blocklist, then a syntax-tree blocklist. Automated security review got around both on paper (names built from string pieces).
- **Now:** on macOS, `sandbox-exec` enforces localhost-only network, writes only to output folders and no reads of the home folder or `golden/`. A hostile test with 8 escape attempts was blocked on all 8 (run again on 2026-12-03: `loop/evidence/W5/sandbox-hostile.log`). The syntax check stays as a first filter.
- **Trade-off:** macOS only, and Apple marks the tool deprecated. A container is the portable answer; Docker was not running.

## 2026-12-03: building the rest with an agent loop
- **Choice:** a driver (`loop/run.mjs`) starts a fresh builder per step and a separate verifier; only `loop/loop.mjs` changes a step's status.
- **Rejected:** one long agent session (fills up, stops at limits, judges its own work).
- **Trade-off:** it guards against mistakes and shortcuts, not against a hostile agent; there is no OS sandbox around the sessions.

## 2026-12-03: limits are per hunt, not per model call
- **Before:** `--max-budget-usd` and the step count applied to each `claude -p` call, so a hunt with N findings could spend N+1 times the cap.
- **Now:** one budget per hunt; exploring and each test writer get only what is left, and once it is spent the remaining findings stay unproven. The config names were kept. `max_wall_min` stays per call.
- **Trade-off:** a call killed for steps reports no cost, so the estimate misses that call.

## 2026-12-03: model outages stop the hunt, a broken test writer does not
A usage limit, sign-in or billing error says nothing about the app, so `hunt` and `eval:week1` exit 3 and do not score it. A test writer that fails for any other reason costs only its finding.

## 2026-12-03: the eval has a gate
`npm run eval:week1 -- --gate` exits 1 unless recall is at least 4 of 5, no proven test is wrong and every hunt finished (the numbers in `docs/TARGET.md`). Scoring itself did not change. The gated run passed: `docs/score-week1-fourth.md`.

## 2026-12-03: wrong tests on a clean run were fixed in the app, not in the prompts
The third run's 3 wrong tests each caught a real TaskDeck defect nobody planted. Fixing the app (with baseline tests) keeps "fails with all bugs off" meaning "wrong test"; telling the fuzzer to stop looking would have hidden real bugs.

## 2026-12-03: the demo is timed by a script
`npm run demo:time` runs `demo:week1` twice and fails on a non-zero exit, a run of 6 minutes or more, or no proven bug. Two runs took 2m 55s and 4m 34s (`loop/evidence/W4/times.md`).

## Hand-written loop: what was tedious
I first built a tiny agent by hand: ask the AI for the next step, do it in the browser, report back, repeat. It worked and found one real bug, a delete button with no name. But I had to handle everything myself: remembering the conversation, checking the AI's answers, dealing with errors, and stopping it before it cost too much. That is the work a framework saves.

Code and saved run: `scripts/raw-loop.ts`, `loop/evidence/W5/raw-loop-live.log`.

## Reflection on the framework
- **What it made easy:** controlling the browser, tracking cost, and keeping a record of every step.
- **What was hard:** making it stop. The built-in step limit did not work reliably, so we count the steps ourselves and stop the run.
