# Decisions

Dated choices with reasons. Newest at the bottom.

## 2026-12-02: Problem and scope
User: the prior-auth coordinator at a physician practice; the ordering clinician signs off.
Scope: one service (lumbar spine MRI, CPT 72148/72149/72158), two fictional insurers with
different rules, synthetic charts only.
Why this slice: it has real branching (auth needed or not, red flags, prior imaging), the
evidence is spread across several record types, and the criteria are public
(ACR Appropriateness Criteria, Low Back Pain).
Data: simple JSON patient files with hand-written notes, not Synthea. They are faster to write
to a known expected answer, and Synthea can come later. No real patient data.

## 2026-12-03: Framework: LangGraph
Shortlist: LangGraph, CrewAI/AutoGen, PydanticAI, scored against the needs below (not popularity).
Spike: only LangGraph, on Dec 4 (the raw loop's tools wired into a graph, then grown into the build).
  The playbook asks for the top 2. The PydanticAI spike was skipped because the lead confirmed LangGraph
  on Dec 3 and time was short. That is a known gap, not a comparison we ran.
Needs: pause for clinician sign-off and resume, branching by insurer and red flags,
  structured output, step-level trace, OpenAI-compatible endpoint, open source.
Why LangGraph: prior auth is a stateful, branching, human-in-the-loop workflow, not an
  open-ended chat. CrewAI/AutoGen lean on autonomous multi-agent conversation (less
  predictable, more tokens), a weak fit for strict clinical guardrails. LangGraph gives an
  explicit state machine, `interrupt()` + a checkpointer for the pause, and control over
  routing. Confirmed with Shunmugavel M (office hours, Dec 3).
PydanticAI: strong typed outputs, but pausing for a human and resuming is less native. We
  still use Pydantic, for validation at the edges.
Trade-off: more upfront graph design than a single agent call. The agentic freedom is kept
  inside gather_evidence.

## 2026-12-04: Raw loop first (src/priorauth/raw_loop.py)
Built the loop by hand before the graph, and checked it against the real model (gpt-4.1, case_002:
correct `needs_more_info`, 8 tool calls, trace `traces/raw-case_002-*.jsonl`): model call → tool call → result → repeat, with two read-only tools
(`get_policy_criteria`, `search_record`), MAX_STEPS = 10, a Pydantic-validated JSON answer
with one repair turn, and a JSONL trace line per step.
What was tedious:
- **Tool schemas by hand.** The JSON schema for each tool has to match the Python function's
  arguments, and the two drift apart easily.
- **Carrying state.** Everything lives in one growing `messages` list. Pulling the evidence
  back out of it for the final answer, or for a UI, means parsing it again.
- **Bad JSON.** The repair turn, its counter and the "invalid twice" exit are all hand-written branches.
- **Trace plumbing.** Every call site has to remember to log tokens and latency.
- **No streaming.** Partial output would need its own plumbing; the UI polls the trace file instead.
- **No way to pause.** Stopping for a clinician and resuming hours later would mean
  writing our own persistence and resume logic.
- **The model chose the status.** In the raw loop the status is a field the model fills in.
  It stays within the enum, but nothing stops it from returning `ready_to_submit` with
  C2 marked `insufficient_evidence`. That made the case for setting the status in code.

## 2026-12-04: Graph design: fixed route, one agentic step
- Route: load_order → check_auth → get_policy → gather_evidence ⇄ evidence_tools → evaluate →
  set_status → clinician_review. Only gather_evidence chooses its own next step.
- The evidence loop is two graph nodes (`gather_evidence` model turn, `evidence_tools`
  execution) with a conditional edge, not a hidden inner loop. Each turn is checkpointed and
  shows up as its own node in the trace and the UI.
- **Status in code.** `set_status` applies fixed rules (status_rules.py). The model only
  judges criteria, and it does so in a separate `evaluate` call that returns JSON validated by Pydantic.
- **No-auth path goes check_auth → set_status → clinician_review**, not straight to review,
  so set_status is the only node that ever writes a status. The run still makes no evidence
  search and no model call (tested).
- **Citations are validated in code.** IDs the model never retrieved are dropped, and `met`
  without a valid citation becomes `insufficient_evidence`. Empty searches get IDs
  (`search-N`) so absence can be cited (e.g. C5 "no prior MRI").
- **count_weeks tool.** Therapy duration comes from visit dates, because notes can contradict
  each other (case_005).
- **Missing items use a fixed vocabulary** from the policy YAML, derived from criterion results
  in code. That keeps `must_flag` checks deterministic and stops the model inventing labels.
- **Step limit:** on the last allowed turn, tools are withheld and evidence is marked incomplete.
  A "ready" result then becomes `route_to_clinician`.

## 2026-12-04: Deviations from the Week 1 plan, with reasons
- **State is a TypedDict of plain JSON, not one Pydantic model.** Checkpointers serialise
  state, and keeping it JSON-native avoids custom-type (de)serialisation issues. Pydantic still
  validates every boundary: model output (`EvaluationOutput`), final packet (`Packet`) and
  clinician input (`ClinicianDecision`).
- **thread_id = run_id (`<case_id>-<ms>`), not case_id.** Re-running a case on the same
  thread would mix state with the earlier run. Week 2's case chat can map case → latest run.
- **SqliteSaver already in the API** (MemorySaver in CLI/evals). The UI pauses a case and the
  clinician resumes it later, so the pause has to survive an API restart (including
  `--reload`). It took one extra dependency and four lines.
- **Tool schemas come from typed Python functions** (`convert_to_openai_tool` from
  langchain-core), and the model is called with the OpenAI SDK directly rather than through
  ChatOpenAI. This keeps exact control of the request (temperature 0, tool_choice) and of
  token and latency tracing against the headless wrapper.

## 2026-12-04: Evals
15 cases (five Monday examples + ten variations: short physio, recent MRI, justified repeat MRI,
cancer history, uncoded diagnosis, noisy chart, same patient under two insurers, no follow-up,
improved symptoms). Six crude checks: schema, status, flags, path (must_call / must_not_call /
red-flag path), pause at clinician_review within the step limit, and no approve/deny wording.
Results are saved to traces/eval_results_*.json.
Plumbing tests run with a scripted fake model (`tests/`) so the graph can be checked without a
key. They are kept separate from the evals, which measure the real model.

## 2026-12-04: UI: FastAPI + React
A coordinator worklist is the natural surface: run a case, watch the trace, read the packet with
clickable citations, sign off as the clinician (this resumes the interrupted graph), and run the
golden set. The API runs graph work in background threads and the UI polls. Streaming is not
needed this week.

## 2026-12-04: Friday reflection
What LangGraph made easy:
- The clinician pause. `interrupt()` + a checkpointer replaced code I would otherwise have to
  write and test. Resume is one `Command(resume=...)`.
- Routing as data. The no-auth shortcut and the evidence loop are conditional edges, and the
  graph can be drawn (`/api/graph`), which helps the audit story.
- Per-node state updates instead of one growing message list. The evidence list, tool history and
  results are first-class fields the UI can read.
What got in the way:
- A node that calls `interrupt()` re-runs from the top on resume. Logging before the
  interrupt would duplicate trace lines, so the pause is logged by the runner instead.
- The default recursion limit (25 supersteps) is lower than 3 + 2×MAX_STEPS + 3, so it has to be raised.
- Some of the abstractions (messages reducers, ChatModel wrappers) are more than this graph needs.
  Plain lists and the OpenAI SDK were simpler and easier to trace.
Eval result: **15/15 on the final run** (gpt-4.1, `traces/eval_results_20261204-112531.json`), about
166k tokens in / 16k out for the whole set, about 9 s per case. That is one run. The three runs before it
scored 14, 13 and 14 out of 15 (see the entry below), so the honest claim is "passes now, with run-to-run variance".
Three runs per case is planned for Week 3.
The fixes for C3 and duplicate searches came from failures on this same set, so 15/15 shows the
fixes work, not that the agent generalises. A held-out set comes in Week 3.
Surprise: the first failure was the wording guardrail catching clinical language. "Patient
**denies** saddle anaesthesia" is not a coverage denial, but a crude check can't tell the difference.
Different paths: case_004 (no auth needed) makes zero model calls, case_009 (cancer history) stops after
3 model calls once it finds the red flag, and case_011 (noisy chart) takes 6 calls and has to ignore 2025 knee
physiotherapy and a 2024 CT. case_005 measures visit dates with `count_weeks` instead of trusting
either note.

## 2026-12-04: First real eval runs and fixes (model: gpt-4.1 via api.openai.com)
Switched from the bootcamp wrapper to an OpenAI key in `.env` (empty `OPENAI_BASE_URL` = api.openai.com).
Chose gpt-4.1 because it takes temperature 0 and tool calls. The client drops `temperature` automatically
for models that reject it, so a GPT-5.x model is a one-line `.env` change.
- Bug: an empty `OPENAI_BASE_URL` in `.env` was passed to the SDK as `""` (connection error).
  Fixed: empty now means the default endpoint.
- Run 1, 14/15. case_001 failed the wording check: "note specifically **denies** saddle anaesthesia".
  Kept the check strict (the word can mean a coverage decision) and told the model to write "reports no"
  for patient-reported negatives.
- Run 2, 13/15. Two failures from my own rules and prompts, not the model:
  - case_002: no physiotherapy at all, the model said C3 not_met, and my rule read C3 not_met as "symptoms
    improved, so route to the clinician". Fixed the rule: C3 not_met routes only when C2 shows therapy actually
    happened. Otherwise it is missing documentation.
  - case_014: right answer, but it used all 10 turns hunting for a follow-up note that doesn't exist, including
    the same `Observation "pain"` search three times. Added a cheap loop guard (an exact repeat of a tool call
    is not re-run, and the model is told so) and a prompt rule: two empty queries means absent, move on. Full
    loop detection is still Week 2.
- Run 3, 14/15. case_014 again: the model labelled "no follow-up documented" as C3 not_met. Clarified C3 in
  the policy: not_met only when improvement is documented, and no post-therapy record means
  insufficient_evidence.
- Run 4, 15/15.
Each fix is covered by a plumbing test (21 tests).

## 2026-12-04: Docker Compose
Everything runs with `docker compose up --build`: `api` (FastAPI + agent, uv-built image), `web` (nginx serving
the React build and proxying `/api`), and an on-demand `evals` job. `traces/` and `.checkpoints/` are
bind-mounted so traces stay in the repo for the evaluator and paused cases survive restarts. The containers run
in Asia/Kolkata time so trace and eval filenames sort correctly next to ones written on the host.

## 2026-12-04: UI end-to-end tests (Playwright)
`e2e/test_ui.py` drives the real app in Chrome: all 15 cases run from the worklist and are reviewed by
the "clinician" (sign_off / return_for_info / decline, rotated), plus search and filter, the patient chart,
the policy page, run history and the Evaluations page. Stable `data-testid` hooks were added to the UI for this.
First headed run: 21/21 UI tests passed in 3m44s. The golden set run from the Evaluations page in that
session scored 14/15. case_005 reached the right status but skipped `count_weeks` (it passed every check,
count_weeks included, in its own UI scenario minutes earlier). That is more evidence of run-to-run
variance and argues for the Week 3 plan of 3 runs per case.

## 2026-12-04: Re-test before submitting (three new failures, three fixes)
Re-ran everything before submitting. Before the fixes, the golden set scored 14/15 (CLI,
`eval_results_20261204-160325`), 14/15 (UI, `-161737`) and 13/15 (CLI, `-161925`). Three different problems:
- **case_002 said ready_to_submit with no physiotherapy at all.** The model read C2's "(physiotherapy visits,
  with or without NSAIDs)" as "NSAIDs alone count". That is the most dangerous kind of error here, and the
  policy text invited it. Rewrote C2: physiotherapy visits are required, and NSAIDs never meet it on their own.
  case_002 then passed 5/5 runs.
- **case_012 called 5 weeks of physio "met" against a 6-week rule.** The model called `count_weeks`, cited
  "5.0 weeks", and still got the comparison wrong. The comparison now runs in code: if C2 is "met" but its
  cited `count_weeks` span is below the insurer minimum, it becomes not_met and a guardrail is logged. This
  follows the project's rule that code, not the model, decides anything mechanical. Covered by a new plumbing test (22 tests).
- **The paused-run database was corrupted twice** (`database disk image is malformed`). Cause: `tests/test_api.py`
  imports the API, which opened the real `.checkpoints/checkpoints.sqlite`. Running the unit tests on the Mac while
  the Docker API had the same file open corrupted it (SQLite can't be shared across the host/VM boundary). The path
  is now `PRIORAUTH_CHECKPOINT_DB`, and the tests point it at a temp file. Verified by running the unit tests
  5 times during a full UI run: database integrity ok.
Two smaller fixes: the run API now reads the run state before the trace (a ~ms race could show "awaiting
review" without the pause event, leaving the graph strip on "pending"), and the scroll e2e test waits for the
worklist to load.
After the fixes: **15/15 (CLI, `-162142`), 15/15 (CLI, `-162237`), 15/15 (UI, `-163131`)**, and 22/22 Playwright
tests. The 13/15 UI run in between (`-162606`) was the database corruption, not the model.
Still open: case_014 sometimes uses all 10 evidence steps searching for a follow-up note that doesn't exist
(right status, but the pause check fails). It failed 1 of 3 isolated re-runs (`traces/reruns/`). Loop detection is Week 2 work.
The same caveat as above applies, more strongly now: these fixes also came from failures on this set.
