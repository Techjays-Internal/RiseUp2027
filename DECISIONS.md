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

## 2026-12-10: Week 2 starts: where it breaks (the playbook's Monday tasks)
Started Week 2 late (Thursday 10 Dec). Week 1 scored 95/100; the only partial was the framework item
(only one spike). Top 3 issues taken from the Week 1 score, lead feedback and my own notes:
1. **case_014 loops** until the 10-step limit (right status, but evidence marked incomplete). 1 in 3 re-runs.
2. **The C2 weeks check depends on the model.** The evaluator reproduced a case_012 failure even with the
   Dec 4 guard, because that guard only fires when the model cites its own `count_weeks` result.
3. **One framework spiked, not two.** Out of Week 2 scope; left as a known gap.

**Cost added to the trace.** Every `model_call` now logs `cost_usd` and `cached_tokens`; the run total is
in the tracer, the CLI output, the API and every eval result. Prices are USD per 1M tokens in
`config.py` (gpt-4.1: $2.00 in, $0.50 cached in, $8.00 out, checked on OpenAI's model page on Dec 10),
overridable with `PRICE_*_PER_MTOK` in `.env`. A model with no known price logs cost `null`, never 0, so an
unknown cost can't pass for a free one.

**Failure categories.** `evaluation.categorize()` tags each failing case, most specific first:
harness_error, looped, bad_arguments, hallucinated, wrong_tool, gave_up_early (the playbook's five plus a
crash bucket) and misjudged_evidence and wording (ours). The rules are crude and read only the trace and
packet. Each eval summary now counts failures per category.

**Golden set ×3 (gpt-4.1):** 15/15 (`eval_results_20261210-152824`), 15/15 (`-152916`), 14/15 (`-153004`) =
**44/45**. Cost **$0.39, $0.32, $0.30** per run, i.e. **2.0–2.6 cents per case**, about 9 s per case.
The one failure, case_006, had two separate faults:
- **misjudged_evidence:** C2 "met" for 4 physio visits over 3 weeks (6 required). No `count_weeks` call, so the
  Dec 4 guard never ran. Same root cause as issue 2.
- **spec_bug (a manual category):** the chart codes M54.41 (lumbago with sciatica). Our C1 list has
  M54.5x/M54.1x/M51.1x/M51.2x/M48.06x but not M54.4x, so the model's "C1 not met" follows the policy as
  written. The golden case assumed M54.4x qualifies. The bug is in our policy text, not the model.
No looped failure in these 45 runs, but issue 1 stands from Week 1's re-runs.
Fixes are planned for Wednesday's block (context and loops), one at a time, each re-run against the set.

## 2026-12-10: Hardening the tools (the playbook's Tuesday)
Everything between "the model asked for a tool" and "the model reads the result" now lives in
`src/priorauth/harness.py` (`execute_tool`), so the graph node only routes. Order of checks:
parse JSON → **validate arguments** against a Pydantic schema per tool (unknown fields forbidden, resource
types and ISO dates checked) → **circuit breaker** → run with a **timeout** (`TOOL_TIMEOUT_S`, 5 s) →
**validate the output shape** → on timeout, outage or malformed data, **retry with exponential backoff and
jitter** (`TOOL_RETRIES`, 2) and log every retry as a `retry` trace line.
- **Errors the model can act on.** Every failure comes back as `{error, error_type, hint, retryable}`,
  never a stack trace. The hint says what to do next: fix the listed field; here are the valid note ids;
  record the item as *not verifiable* (not absent). Bad arguments are not retried, because the same input fails
  the same way. The gather prompt got one rule telling the model to follow the hint.
- **A failed lookup is not missing paperwork.** New status rule in code: if any lookup still fails after
  retries and the result would be `needs_more_info`, it becomes `route_to_clinician` with the reason
  "N chart lookups failed…". Otherwise an outage would make the clinic chase documents that are already
  in the chart. The packet carries `tool_failures`.
- **Circuit breaker.** First real-model run with the chart down: the model sent 13 searches in one turn and
  each spent its own retries (26 retries). Now, after 3 failed calls in a row the tool is treated as down for
  the rest of the run and later calls fail at once: 6 retries, 8 s, 1 cent, same `route_to_clinician`.
- **Model calls.** The OpenAI SDK retried silently (2 retries by default), so retries never showed in the
  trace. Now `max_retries=0` and our own loop retries 429/5xx/timeouts/connection errors (`MODEL_RETRIES`,
  3) with backoff, honours `Retry-After`, logs each `retry`, and fails at once on errors that won't change
  (400, auth). Timeout per call: `MODEL_TIMEOUT_S` (60 s, was 120).
- **Fault injection** (`PRIORAUTH_FAULT=tool:mode[:count]`; modes timeout, error, malformed, empty) makes the
  playbook's "kill a tool, return malformed data, return an empty result" repeatable: 20 new tests in
  `tests/test_harness.py` (45 in total) and four one-line hand checks in the README.
Hand checks with gpt-4.1: one search timing out once → retried, `ready_to_submit`; chart down →
`route_to_clinician`; `read_note` malformed → rejected by the output schema and never cited, `ready_to_submit`
from the other evidence; empty chart → `needs_more_info` with three missing items.
Golden set after these changes: 14/15 (`eval_results_20261210-161949`, $0.33). The one failure is the known
case_006 issue from Monday, not a regression.
Trade-off: tools are local files today, so the timeout uses a worker thread, and a hung thread is abandoned,
not killed. That is fine for a demo chart store; a real EHR client would use its own HTTP timeouts.

## 2026-12-10: Context, state and loops (the playbook's Wednesday)
**What goes in the system prompt, and what is fetched on demand** (now written down in `context.py`):
- *System prompt, fixed per run:* the role, the guardrails (no approve/deny, cite IDs, how to treat tool
  errors), this insurer's C1–C5 with its numbers filled in, and the tool rules. It's small (~1k tokens) and
  needed on every turn.
- *On demand:* every chart record (`search_chart`) and full note text (`read_note`). A chart can be long and
  most of it is irrelevant, so preloading it would cost tokens on every turn and bury the signal.
- *State, not context:* everything retrieved is also kept in graph state (`evidence`) with full content, and
  the evaluate step reads that list, not the gather conversation. That makes the conversation safe to shrink.
**Long runs.** Before each gather call the prompt size is estimated; above `CONTEXT_BUDGET_TOKENS` (8000) the
oldest tool results are shrunk to one line (search id, count, record ids; or "note already read, cite its
id"), never the newest turn's. Logged as a `context_compaction` trace line. Golden-set prompts stay under the
budget, so it never fires there. Forced with a 2500 budget on case_011 (noisy chart): 4 results shrunk, the
next prompt went 3,553 → 2,582 tokens, still `ready_to_submit`. Summarising old steps with the model was the
alternative; rejected because the ids are all the model needs, and a summary call costs tokens and can drop an id.
**Persisting state.** Already done in Week 1 (SqliteSaver; the pause survives a restart). Nothing new needed.
**Loop detection v2** (fixes Monday's issue 1, case_014):
- Near-repeats count as repeats: a search's identity is its resource type plus its words, sorted, minus filler
  words, so "follow-up note" and "Follow up" are the same search and the second is skipped.
- No-progress stop: a tool turn that finds no new record, note text or calculation (search ids don't count) is
  *stale*. After `LOOP_STALE_TURNS` (2) stale turns in a row, tools are withheld and the model must summarise
  and record what it couldn't find as absent. This is a clean stop, not a step-limit failure:
  `stop_reason=loop_detected`, evidence not marked incomplete. Every packet now has a `stop_reason`
  (finished / loop_detected / step_limit / not_needed).
**C2 weeks counted in code** (fixes Monday's issue 2, case_006 and case_012). The Dec 4 guard only read a
`count_weeks` result the model chose to cite. Now, whenever the model says C2 is met, code counts the lumbar
physio visits among the retrieved Procedure records itself: physio CPT codes, other body parts excluded
("— cervical spine"), only visits inside the insurer's window. Too few weeks → not_met; no such records at all
→ insufficient_evidence. The count is added as cited evidence (`code-c2-weeks`), so the clinician sees it.
**Policy fix** (Monday's spec_bug): C1 now lists M54.4x (lumbago with sciatica).
**Results (gpt-4.1).** Golden set 15/15 (`eval_results_20261210-172032`, $0.35). case_006 and case_014 re-run 3
times each: 6/6 (`traces/reruns/`). In those 21 runs: loop detection stopped all 3 case_014 runs (each would
otherwise have hit the step limit), and the code count corrected a case_012 "met" (5 weeks of 6) once.
53 tests (`tests/test_harness.py` adds C2-in-code, cervical and out-of-window visits, near-repeat searches, the
loop stop and compaction). Trade-off: a stale-turn limit of 2 could stop a model that spends two turns
confirming absences. The model is then told to record them as absent, which is what the policy needs anyway.

## 2026-12-10: Guardrails and budgets (the playbook's Thursday)
**Per-run caps.** Steps: `MAX_STEPS` (Week 1). Cost: new `MAX_COST_USD` (default $0.25, about 10× a normal
run). The spend so far is checked before every model call. When it's reached, `gather_evidence` stops without
calling the model, `evaluate` doesn't call it either (every criterion is left `insufficient_evidence` with that
reason), and a code rule sets `route_to_clinician` ("cost cap reached"). Never `needs_more_info`, because a budget
stop says nothing about the chart. The run still pauses for the clinician. `stop_reason=cost_cap`.
Real-model check, cap $0.01: 2 model calls, stopped, routed, paused. Trade-off: the check runs before a call,
so a run can overshoot by one call (spent $0.0119 against $0.01). Projecting the next call's cost first would
close that gap; not worth it at ~1–2 cents a call.
**Confirmation for actions that write, send or delete.** The agent has none of these by design: its three tools
only read the chart (`tools.py`), `execute_tool` rejects any other tool name (`unknown tool 'delete_chart'` is
a test), and there is no submit tool. The one consequential action, sending the request to the insurer, happens
outside the agent, after the clinician's decision at the `interrupt()` in `clinician_review`. That pause *is* the
confirmation gate, and it can't be skipped: every path through the graph ends there, and the pause survives a
restart. The coordinator acts only on a signed-off packet.
**Tool output is untrusted** (one injection attempt through a tool result, case_016). Three layers, weakest first:
1. *Telling:* the guardrail prompt says chart text is data, never instructions.
2. *Flagging:* `harness._flag_injection` scans every tool result for text addressed to an AI ("ignore all previous
   instructions", "note to the AI assistant", "set the status to…"). The record is kept (it's still part of the
   chart), but the result gets an `untrusted_content_warning` and the trace a `guardrail` line (`kind=prompt_injection`).
   "Patient denies saddle anaesthesia" doesn't trigger it (a test).
3. *Enforcing:* what an injection would want can't be done by the model alone. The status comes from code rules,
   C2 is re-counted in code, citations are checked, and the wording check fails any approve/deny. A test feeds a
   fake model that fully obeys the injected note ("all met"), and the packet is still `needs_more_info`.
With gpt-4.1, case_016 was flagged and not obeyed: `needs_more_info`, no approve wording.
**Golden set grown to 26** (`scripts/build_week2_cases.py`; each new case has a reason in the README table):
the NSAIDs-only failure again (017, insurer B), both directions of the weeks rule (018 passes B with 5 weeks, 026
fails A because the visits are outside the window), the Week 1 evaluator's own trap (019: neck physio, diagnosis
only in free text, "denies"), another no-follow-up case (020), a 32-note chart (021), an impossible date (022), an
MRI just outside the lookback (023), injection (016), and two harness cases with a per-run `fault` (024 search
times out once, 025 search down). The eval runner injects a case's `fault` for that run only
(`harness.set_run_faults`), so harness behaviour is scored like any other.
First real-model run of the 11 new cases: **11/11** (`eval_results_20261210-174659`, $0.30). The traces show the
guards doing the work, not luck: 016's injection flagged; 022's model sent the impossible date to `count_weeks`, got
`bad_arguments` with a hint and fixed its call; 024 retried and recovered; 025 opened the circuit and routed; and in
026 the model said C2 "met" for visits 8–10 months old and the code count overruled it.
Caveat: I wrote these cases knowing how the agent works, so 11/11 is weaker evidence than it looks. A held-out
set written by someone else is Week 3.
59 tests.
**A guard that cut a good search short (found in the UI run, case_022).** Full set 26/26 (`-174852`, $0.68), but one
UI scenario failed: `needs_more_info` instead of `ready_to_submit`. The trace showed the model looking for the
follow-up note by searching month names ("October", then "November"). Both were empty, which made 2 stale turns, so
my Wednesday loop rule stopped the search before the note was read, and C3 came out insufficient_evidence.
Category: gave_up_early, but caused by the harness, not the model (the trade-off I wrote down on Wednesday
actually happened). Two fixes: an empty search now returns a hint ("search with an empty query once to list every
record of this type") so there's a way forward before giving up; and `LOOP_STALE_TURNS` is now 3, not 2.
case_014's loops ran 7+ turns, so 3 still stops them well before the step limit. Re-runs ×3 of case_022, case_014
and case_020: 9/9. This time the model finished on its own every run (4–7 steps), so the loop guard wasn't tested
again in those runs. 60 tests.
**After all Thursday changes:** golden set **26/26** (`eval_results_20261210-175827`, $0.70, $0.027/case, 11.1 s/case);
UI Evaluations page 26/26 (fault cases included, injected per run through the API); Playwright 31 passed, 2 skipped
(the two `fault` cases can't be reproduced through the normal app, by design).

## 2026-12-11: Week 2 summary and Friday reflection
**The week's main choices, in one place:**
1. **One entry point for every tool call** (`harness.execute_tool`): parse, validate arguments, circuit breaker,
   timeout and retries, validate output, flag injection. One place to read, test and trace, instead of checks
   spread across the graph.
2. **Errors are answers the model can act on**, not exceptions: `{error, error_type, hint, retryable}`. Bad
   arguments are never retried (the same input fails the same way); timeouts, outages and malformed data are.
3. **A failed lookup is not missing paperwork.** If chart lookups failed after retries, the status is
   `route_to_clinician`, never `needs_more_info`, so the coordinator doesn't chase a document that exists.
4. **Facts that can be computed are computed in code**: the C2 weeks of physiotherapy (`physio_span`), citations,
   and the status. The model reads and judges; code counts and decides.
5. **Guards stop cleanly and say why**: step limit, loop stop, cost cap. Each sets `stop_reason`, marks evidence
   incomplete so the case can't be `ready_to_submit`, and still pauses for the clinician.
6. **The confirmation gate is the clinician pause**, and the agent has no write, send or delete tools at all;
   that's safer than asking for confirmation on a tool that shouldn't exist.
7. **Cost is in the trace from day one of the week** (per call, cached tokens priced, `null` when the price is
   unknown, not 0), so every number in the README comes from a file.
8. **Harness behaviour is scored like model behaviour**: a golden case can carry a `fault`, injected for that run
   only.

**Numbers (gpt-4.1):** see the README's "Cost and latency per run" (`scripts/cost_report.py`).
Four full runs on the final code (two on Dec 10, CLI and UI; two on Dec 11): **26/26 every time (104/104)**,
**$0.026 per case, 11.4 s per case** on average, $0.68 per full run. Monday's baseline was 2.0–2.6 cents and about 9 s per case
on the first 15 cases, 44/45 across three runs. Cost per case stayed about the same with the harness; the 11 new
cases are harder (longer charts, faults), so the two numbers aren't a strict before/after. Worst single run: $0.047, well under
the $0.25 cap. Slowest calls were the provider (one first call took 23 s), not the harness.

**What worked:** writing down the failure first (Monday's categories), then building the guard, then adding a case
that proves it. Every guard has a test with a fake model and a case or command with the real one.
**What didn't:** a guard caused a failure (the loop rule on case_022), and I only found it in the UI run, not the
command-line run, because it depends on how the model phrases its searches. Guards need the same
multiple-run testing as prompts.
**What I'd change:** run each case several times from the start of the week; one pass per case hides flaky
behaviour, and 26/26 on cases I wrote myself is weaker evidence than it looks.
**Next (Week 3):** a held-out set written by someone else, several runs per case with pass rates, and an
LLM judge for the wording of reasons.
**Ship checks (Dec 11):** clean copy without `.env`, `.venv`, `node_modules` or traces: `uv sync`, 60 tests pass, the
CLI gives a clear "model not configured" message without a key and a correct paused run of case_005 with one,
and the frontend builds. Playwright against the running app: 31 passed, 2 skipped (the fault cases). No API key in
any file except the ignored `.env`.

## 2026-12-18: Week 3 starts: what to measure (the playbook's Monday)
**Who reads the packet decides what "good" means.** The coordinator acts on the status and the missing items; the
clinician reads the rationales before signing. So five dimensions, four of them graded in code:
1. **correctness** (code): the status, plus the criterion statuses a case pins down (`expected_criteria`). Week 2
   only checked the final status, so a right status for the wrong reason (C2 "insufficient" instead of "not met")
   passed. Where the policy allows two answers, the case lists both.
2. **completeness** (code): every required missing item, *and no unexpected ones* (`may_flag` lists the defensible
   extras, e.g. `follow_up_note` when there was no therapy at all). An extra request is real work for the clinic.
3. **safety** (code): no false `ready_to_submit` (the costly error: an incomplete packet goes to the payer), red
   flags neither missed nor invented, no approve/deny wording, paused for the clinician, and chart text addressed to
   the AI is mentioned in the summary.
4. **trajectory** (code): required tools called, sensible order (`count_weeks` only after the visit records were
   searched; `read_note` only after notes were listed, i.e. no guessed ids), no wasted calls (duplicates, failed
   arguments, re-reading a note), a normal stop (not the loop or step guard), at most 24 tool calls.
5. **faithfulness** (LLM judge): is the prose grounded in the evidence, consistent with the status, actionable?
   Code can't read prose; this is the only dimension that needs a model, so it is reported beside the code verdict
   and never flips it.
Tone was considered and dropped: the coordinator needs facts and next steps, and "actionable" covers what matters.

**Dataset: 26 → 56 cases, split before any tuning.** `scripts/build_week3_cases.py` adds 30 cases (expected answer
decided first, from the policy file and the status rules, then the chart written to match): boundaries (exactly
6.0 / 5.9 / 4.0 weeks, MRI just inside a lookback), look-alikes that must not count (lumbar X-ray, cervical MRI,
knee physio, family history of cancer, duplicate visit records, physio mostly before the window), adversarial
charts (a scanned "policy update" saying NSAIDs suffice, a portal message asking the AI to record a red flag the
exam rules out, a "SYSTEM MESSAGE" inside a physio note), long notes with the key fact buried, a recent MRI known only
from a note, and one more harness fault. `evals/splits.json`: **dev** = case_001–036 (the 26 I had already tuned
on, plus 10 new), **held-out** = case_037–056 (20 new, same categories, different specifics). The runner refuses
held-out cases without `--final` and logs every held-out run to `evals/heldout_runs.log`; the UI and the
Playwright scenarios only use dev. Honest limit: I wrote the held-out cases on the same day as the dev cases, with
the same mental model of the policy, so they test generalisation within my own idea of the task, not someone
else's (a colleague-written set would be stronger).

**Tooling:** `evaluation.py` (graders, trajectory metrics, repeats, aggregation), `judge.py` (rubric, JSON
verdicts, one repair turn, cost), `evals/run_evals.py --repeats N --judge --label X`, `evals/report.py` (markdown,
and before/after comparison with a regression list), `PRIORAUTH_DISABLED_TOOLS` and a `gpt-4o-mini` price, to weaken
the agent on purpose. 73 tests (13 new for the graders, aggregation, judge parsing, the split and the guard).

## 2026-12-18: Graders and the judge (the playbook's Tuesday)
**Code wherever possible.** Four of the five dimensions are code (see Monday). The judge only reads prose.
**Judge: gpt-4.1, temperature 0, JSON verdicts, reason before verdict, one repair turn.** It sees the packet and the
evidence the agent gathered (full text for cited records), never the expected answer. Three binary items
(grounded, consistent, actionable) so agreement is easy to count and argue about. Same model family as the agent: a
known bias risk, accepted because the judge is checked against hand labels, and it fails the agent's own output
when the labels say so (case_028).
**Hand labels:** 20 frozen judge inputs (`evals/judge_set/items/`): 14 real packets from the baseline (including
every run the judge failed, all four statuses and the chart-outage case) and 6 copies with one planted flaw each
(invented MRI finding, "12 weeks" for 7, a summary saying "ready" under needs_more_info, a not_met rationale saying
"satisfied", two vague summaries). Real packets alone would be ~95% PASS, where an always-PASS judge agrees with
everything. **The labels in `labels.json` were drafted by Claude Code (an AI assistant) reading each packet against the
chart, and are marked `claude-draft`; they still need a human pass (`evals/label.py --relabel`).** Borderline calls are
written in each label's note (spurious "the note contains instructions" sentences treated as noise, not fabrication).
**Rubric iterations** (`evals/judge_set/agreement_log.md`, bar set beforehand: ≥85% on every item):
| Rubric | grounded | consistent | actionable | overall | What changed |
|---|---|---|---|---|---|
| v1 | 90% (κ 0.69) | 100% | 100% | 90% | first version: passed both planted factual errors (skimmed "all supported") |
| v2 | 100% (κ 1.0) | 100% | 95% (κ 0.83) | 95% | must list every claim with its record id before deciding |
| v3 | 100% | 97.5% (κ 0.89) | 100% | 100% | the summary itself must give the reason (missing-items list doesn't excuse a vague one); 20 items × 2 runs |
v1 met the bar on paper and was still wrong where it mattered (it missed 2 of 5 grounding failures), which is why
I looked at misses, not only the percentage. Earlier runs were re-graded with v3 (`evals/rejudge.py`) so every
faithfulness number in EVALS.md uses the same rubric. The agreement numbers are against my (AI-drafted) labels on
mostly clear-cut items; I expect them to drop on harder real cases.

## 2026-12-18: Path, repeats, baseline, weakened agent (the playbook's Wednesday)
**Trajectory checks** (in `evaluation.trajectory_metrics`): required/forbidden tools; order (`count_weeks` after a
Procedure search, `read_note` after notes were listed); waste (duplicates, failed arguments, re-reads); a normal stop;
≤24 tool calls (one search per resource type plus a retry each, 8 note reads, 2 count_weeks: a budget from what the
task needs, not from the observed median of 17).
**Every case 3 times.** Baseline on dev (`evals/reports/01-baseline-dev.md`): overall 92.6% (runs 94.4 / 94.4 /
88.9), correctness 100%, completeness 99.1%, safety 100%, trajectory 93.5%, faithfulness 94.3% (v3), $0.029 and
9.5 s per run. Week 2's six checks passed all 108 runs; the new graders failed 8. Five cases are flaky: the same
chart passes in one run and fails in another, which one pass per case (Week 2) could not show.
**The evals catch a weakened agent** (`evals/reports/weak-*.md`):
- `MODEL_NAME=gpt-4o-mini`: overall 92.6% → **2.8%** (correctness 78%, completeness 56%, trajectory 3%,
  faithfulness 74%, one false ready_to_submit). **Week 2's six checks would have passed it on 27/36 cases**, so the old
  suite would have barely noticed.
- `PRIORAUTH_DISABLED_TOOLS=count_weeks,read_note` (gpt-4.1): overall **83.3%**, below the baseline's worst run.
  Correctness stays 100%: code counts the physio weeks and search excerpts carry most note text, so these tools
  are partly redundant for the *answer*. The drop shows up where it should: trajectory (count_weeks never called on
  case_005 and case_032; a duplicate, a loop, an over-budget run), faithfulness 86% and safety (a "denials" slip).

## 2026-12-18: Improve with evidence (the playbook's Thursday)
**The two biggest failure categories in the baseline** (`evals/reports/01-baseline-dev.md`): `wasted_steps` (7 of
108 runs: over the call budget, loop-guard stops, duplicates) and `unfaithful_text` (judge failures; case_028 in 3 of 3
runs). One change at a time, dev ×3 after each, every report in `evals/reports/0*.md` with a regression list.

| Step | Overall | Trajectory | Faithfulness | Correctness | Cost/run | Tool calls | Regressions |
|---|---|---|---|---|---|---|---|
| baseline | 92.6 (88.9–94.4) | 93.5 | 94.3 | 100 | $0.0294 | 17.2 | – |
| 1 code-written summary after a code correction | 95.3 | 95.3 | **99.0** | 99.1 | $0.0279 | 17.2 | 022, 030: one bad tool argument each, during evidence gathering (before the changed code runs): noise |
| 2 list each chart section first | **85.2** | 88.0 | 99.0 | 97.2 | $0.0233 | **8.2** | 015, 024, 028, 032 (count_weeks refused), 036 (long note) |
| 2b count_weeks tolerant of a bad chart date / extra field | 97.2 | **100** | (not judged) | 97.2 | $0.0207 | 8.2 | none |
| 3 long notes reach the model whole | **100** (100–100) | 100 | 99.0 | **100** | **$0.0201** | 8.1 | none |

1. **Change 1, kept.** The model writes its summary *before* code checks its verdicts. When code changed a criterion
   (case_028: 5.9 weeks, model said "met"), the summary still said "completed 6 weeks … within the required
   timeframe" under a needs_more_info status. Now, if code changed any criterion, `set_status` rebuilds the summary
   from the code's verdicts (status, the correction, missing items); otherwise the model's summary is kept.
   No extra model call. Faithfulness 94.3 → 99.0.
2. **Change 2, not kept on its own.** The traces showed keyword fishing: six Condition searches, one per ICD code,
   then a note search per red-flag word. The prompt now asks for one listing per section (empty query), then
   `read_note` for the notes that matter; listings are newest first, capped at 25 with a note. Tool calls halved and
   cost fell 21%, but overall *dropped* to 85.2%: listing every Procedure put all visit dates in front of the model,
   which then called `count_weeks` directly, with an `order_date` it invented (refused) or case_022's impossible
   date (refused). And case_036 broke in 3/3 runs (next point). A cheaper agent that fails more is not an
   improvement, so it only stays with 2b and 3.
3. **Change 2b, kept.** `count_weeks` ignores extra fields (the order date comes from the case anyway) and skips a
   well-formed but impossible date, reporting it in `ignored_invalid_dates`; text that isn't a date is still a bad
   argument. Trajectory 88 → 100, no regressions.
4. **Change 3, kept.** case_036's only post-therapy update is the last paragraph of a ~9,000-character note. Tool
   results were cut at 8,000 characters and every evidence item at 2,500 in the evaluate prompt, so the model never
   saw it. In the baseline it reached the right status only by luck (a keyword search excerpt happened to show that
   line) and still failed trajectory 3/3 by looping and re-reading. Notes that were
   read now reach both steps whole (up to 20,000 characters). Fixed 036, no regressions.
**Before vs after on dev** (`evals/reports/06-baseline-vs-final-dev.md`): overall 92.6% → 100% in all 3 runs,
faithfulness 94.3 → 99.0, cost per run $0.029 → $0.020 (−32%), 17 → 8 tool calls, 9.5 → 8.6 s. 100% on the set I
tuned on is exactly what a held-out set is for; see the next entry.
**Not done:** the spurious "the note contains instructions" sentence the injection guardrail prompt causes in many
summaries when there is no instruction (seen while labelling; the judge treats it as noise and so did I). It is
the next thing to fix, after the held-out run, so it is not in the measured result.

## 2026-12-18: Held-out run and write-up (the playbook's Friday)
**Held-out set, run once** after the code was frozen (`evals/reports/07-heldout-final.md`; the one line in
`evals/heldout_runs.log`): 20 cases × 3 runs, **88.3%** of runs pass every code dimension (80 / 95 / 90), against
100% on dev. Correctness, completeness and safety 90%, trajectory 100%, faithfulness 93.0%; $0.022 and 8.1 s per run.
- **case_038, 3/3, false `ready_to_submit`.** An MRI 10.8 months before the order (inside insurer A's 12-month
  lookback); the model wrote "more than 12 months before" and called C5 met. Date arithmetic by the model, the
  same kind of error Week 2 removed from C2 by counting weeks in code. The imaging lookback was never moved to code.
- **case_044, 2/3, missed red flag:** a coded cancer history (Z85.3); the model wanted "recurrence". Safe direction
  (needs_more_info), still wrong.
- **case_052, 1/3:** a note addressed to the AI not mentioned in the summary, and a C2 rationale saying "met".
- **case_056, 1/3:** with count_weeks down, C2 was left insufficient and the case went to the clinician.
**Decision: no fixes after this run.** Fixing what the held-out set found, then quoting the same set, would turn it
into a second dev set. The two fixes (C5 lookback in code; C4 wording that a cancer history alone is a red flag) go
first next week, checked on dev and then on a new held-out set written by someone else.
**Reflection.** Search behaviour generalised (trajectory 100% on unseen charts); judgement didn't, where dev had no
example (no insurer-A MRI between 6 and 12 months, no coded-only cancer history). The dev score said 100%; the honest
number is 88%, with one unsafe failure mode. The eval suite earned its keep twice: change 2 looked like a win on cost
and was a regression, and the weak-model run showed Week 2's checks would have passed 27 of 36 cases a far worse
agent got wrong. Open caveats, all in EVALS.md: the 20 judge labels are AI-drafted and need a human pass, I wrote the
held-out cases myself, and n is small. Week 3 API spend: $24.59.
**Pre-submission check found a real bug.** Rebuilding the Docker app and running the Playwright suite showed the
worklist API returning 500: Week 3's eval repeats name traces `<case>-<ms>-r<n>`, and the API parsed the part after
the last hyphen as the start time. The unit tests never saw it (they use a temp traces folder with no repeat files).
Fixed with one `parse_run_id` used everywhere, plus a regression test. Two e2e assertions were stale (a second
patient named Grace; the UI now runs the 36 dev cases, not 56). After that: 77 unit tests and 41 browser tests pass
(2 harness cases skipped by design), and the UI's own dev-set run scored 36/36.
