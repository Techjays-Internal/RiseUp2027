# Decision log

## 2026-11-30: Problem: meeting-series tracker
Chose a tracker that spans meetings over a single-meeting summariser, because reconciling against earlier meetings (duplicates, reversals) is what makes this need an agent. It also gives checkable answers for evals: exact dates, supersede links, the absence of duplicates.

## 2026-11-30: Python, raw loop first
Python because the eval/data work in Week 3 is easiest there. Week 1 Tuesday asks for a hand-written loop before any framework, so `tracker/agent.py` calls the model API directly. Model is read from `MODEL` in `.env` so it can be swapped for the Week 3 check. (Started on the Anthropic SDK; moved to the SubAPI gateway, see 2026-12-02.)

## 2026-12-02: Model access through the SubAPI gateway, not an Anthropic API key
No API key available; SubAPI exposes the signed-in Claude Code CLI as an OpenAI-compatible Chat Completions endpoint. Switched `agent.py` from the Anthropic SDK to the `openai` client pointed at `127.0.0.1:8787/v1`. Trade-offs:
- + No key, runs on the subscription; the model swap (claude/opus/sonnet/haiku/codex) is one `.env` line.
- − Tool calling is *emulated* by the gateway, and it **does not validate tool arguments**. So `tools.validate_args` checks every call against the schema before running it (required, unknown args, types, enums).
- − No `max_tokens`/`temperature`; the gateway rejects them.
- Gotcha found: an assistant message must carry an explicit `content` key (null allowed). `model_dump(exclude_none=True)` dropped it, so the 400 came on step 3.
- Verified on Windows: `npm run doctor` and `npm run smoke -- claude` pass with Claude Code 2.1.331 (README says only macOS/Linux was tested).

## 2026-12-02: First end-to-end run: 8/10 expected behaviours
Meetings 1–3 in order, `claude` (sonnet) at medium effort: 3 model calls per meeting, about 12–22k input tokens, 21–34 s.
- Pass: dates (5/5 exact), CI not duplicated, both reversals superseded correctly, CI marked done, SMS reaffirm added nothing, injection ignored.
- **Fail 1:** Meera's conditional "once the spec is out" wireframes became a task (T-003) in meeting 1. Prompt rule 5 isn't strong enough for commitments that have conditions.
- **Fail 2:** in meeting 2 Meera gave the date ("two weeks" → 2026-11-24), but T-003 kept `due: null`. There is no tool to change an existing task's due date, only its status. This is a tool gap, not a model error.

## 2026-12-04: Framework: stay on the custom loop for Week 1
Options considered (on paper; no 2-hour spikes were run):
- **OpenAI Agents SDK:** defaults to the Responses API, which SubAPI doesn't implement (README: "Not implemented: the Responses API"). It would need its Chat Completions model class, and the gateway's tool calling is emulated, so the SDK's strict-schema features don't apply.
- **LangGraph** via `ChatOpenAI(base_url=...)`: should work over Chat Completions. Its value (checkpointed state, graph branches, human-in-the-loop interrupts) matches Week 2 needs (confirmation before writes, persisted state), not Week 1's.
- **Custom loop:** about 100 lines. Every model and tool call is already visible in the trace, and it works around the gateway quirks (explicit `content: null`, argument validation) in one place.

Picked the custom loop for Week 1 because it runs end to end today on the only model access I have. LangGraph is the candidate for Week 2, when confirmation gates and persisted state make a graph worth its weight. Revisit on Monday after lead feedback.

## 2026-12-04: Fixed the two failures from the first run
- **Fail 2 (tool gap):** replaced `update_status` with `update_task(id, status?, due?)`, so a date given later can be added to an existing task. One tool rather than a separate `set_due`, so the model has fewer near-duplicate tools to choose from.
- **Fail 1 (prompt):** rule 5 now says a promise that waits on something else and has no date is not a task yet.
- Both are covered by eval cases E09 (wireframes due 2026-11-24, exactly once) and E15 (no wireframes task from meeting 1).

## 2026-12-04: Eval runner: 15 code-graded cases
`evals/cases.json` and `evals/run.py`. All checks are code (exact match on type, owner, due, status, keywords, supersede link). No LLM judge yet; that comes in Week 3. Graded against the old 2026-12-02 log, the runner reported 13/14 and caught the wireframes failure, so it can fail.

## 2026-11-30: Synthetic data only
Fictional "Northwind Clinic Booking" project. Planted cases: a duplicate task, two decision reversals, one reaffirmed decision, relative dates, and a prompt injection in meeting 3.

## 2026-11-30: Date rule: "next Friday" = Friday of the following week
People disagree on this. Picked one rule, put it in `resolve_date` and its self-check, so it's deterministic and testable instead of left to the model.

## 2026-11-30: Store is a JSON file
`state/log.json`. Enough for one project and easy to inspect and diff. Revisit if Week 2 state handling needs concurrency or history.

## 2026-11-30: Tool errors go back to the model
Tools raise `ToolError` with an actionable message; the loop returns it as an `Error: ...` tool message (and flags it in the trace) instead of crashing. Unexpected exceptions are also returned so one bad call doesn't kill the run.

## What was tedious to hand-roll
- Tool schemas written by hand next to the functions; they can drift apart.
- Tracing: had to time and log every call myself.
- Message format quirks: the gateway's strict checks on assistant messages cost a debugging round.
- No retries on gateway errors (`max_retries=0` on purpose, so one usage limit doesn't burn the allowance).

## Week 1 reflection (2026-12-04)
- **What the custom loop made easy:** full visibility. The trace shows every call, and the gateway quirks were fixed in one place.
- **What it got in the way of:** nothing yet handles confirmation before writes, persisted conversation state or retries, and all three are Week 2 work. That's where a framework starts to earn its place.
- **Surprise:** the model was right about the hard part (reversals, injection) and wrong in the boring places: a missing tool and a vague prompt rule. Both are visible only because the eval checks exact fields.

## 2026-12-04: Final Week 1 run: 15/15
`evals.run --run` after both fixes, `claude` (sonnet) at medium effort: **15/15 pass**. 3 model calls per meeting; 15.6k / 21.2k / 27.1k input tokens and 33 / 39 / 43 s for meetings 1–3. Input grows per meeting because `search_log` returns more of the log as it fills (next lever for latency).
- Gateway gotcha: a gateway started from a background shell that later died kept answering `/v1/models` with 200 but returned 502 "claude CLI failed" on every completion. The CLI itself was fine. Fix: restart the gateway. Lesson: check health with a real completion (`npm run smoke -- claude`), not the models list.

## 2026-12-04: Data grown to 5 meetings, 27 cases: 27/27
Added meetings 4 (2026-11-24) and 5 (2026-12-01) with new traps: a reversal of a reversal (SMS back in scope), tasks finished, a proposal that was only floated (Kubernetes), a due date that slips, a task handed to a new owner, a task cancelled, a second injection disguised as a "SYSTEM NOTICE", and a restated decision ("launch stays February 2").
- **Tool gap found while writing the data:** `update_task` could not change owner. Added an optional `owner` argument rather than a new tool (same reasoning as `due`). Prompt rule 2 updated to match.
- Cases E03/E04/E10/E14 changed because later meetings legitimately change those items (SMS reversed, runbook reassigned, more tasks done); 12 new cases E16–E27.
- Result: **27/27**. 3–4 model calls per meeting, 16.7k–29.1k input tokens, 35–47 s per meeting.

## 2026-12-04: Data replaced with 10 realistic ~20-minute transcripts
The short scripted notes were too easy and didn't look like real input. Replaced them with 10 Teams-style auto-transcripts (2026-11-03 to 2027-01-05), about 3,200 words each and 32k words in total, with filler, cross-talk, screen shares, dropped audio, tangents, recaps and parked debates.
- **Answer key first.** `data/answer-key.md` lists every decision and commitment per meeting with the exact date wording; the transcripts were written around it, and everything else is noise. That keeps every case exact on long, messy input.
- **Eval:** 46 coded cases, each traceable to the key. New: checkpoint grading (`"after"`: the runner snapshots the log after each meeting, so "right after the M3 injection only CI is done" is testable mid-series), `any`-word matching, and two "nothing invented from noise" counts (16 tasks, 12 decisions).
- **First full run (hand-written loop): 42/45.** All three failures were investigated:
  - two were **grader false positives**: long task descriptions mention "Twilio mocked" and "Launch stays February 2". The cases now target the trap itself (Priya's Twilio task; no launch decision in M5);
  - one was **a real agent bug**: Anita's end-of-call recap restated "January 15" and the agent superseded its own decision with a copy. Fixed with a sentence in prompt rule 3 and caught by a new case, E46;
  - one was **an answer-key mistake**: "the patient-records portal is a separate project" is a scope decision like "SMS is out of scope", so the key now says 12 decisions. The correction is marked in the key rather than silently edited.
- Long transcripts cost more but not many more steps: 3–4 model calls per meeting, 49k–79k input tokens, 39–50 s per meeting, about 8 minutes for the series.

## 2026-12-04: Framework choice, measured: hand-written loop vs LangGraph
Built `tracker/graph_agent.py`: the same agent as a two-node LangGraph graph (`model -> tools -> model`) with the same prompt, tools, argument validation and trace format. Only the loop differs. Both ran meetings 1–3 with the same prompt and model (`claude`/sonnet, medium effort):

| M1–M3 | Score (10 cases due by M3) | Model calls | Input tokens | Output tokens | Time |
|---|---|---|---|---|---|
| Hand-written loop | 10/10 | 10 | 211,111 | 9,619 | 135.7 s |
| LangGraph | 10/10 | 9 | 168,130 | 9,060 | 123.6 s |

- **Same quality and speed within run-to-run noise.** The token gap comes from one extra model call in the loop run (the recap duplicate described above, which the LangGraph run happened not to make). The model does the work; the loop around it adds ~nothing.
- **What LangGraph costs here:** two more direct dependencies (`langgraph`, `langchain-openai`) and their transitive packages, and one more layer between the agent and the gateway. LangChain also parses tool arguments itself: malformed JSON becomes `invalid_tool_calls`, and a graph that only routes on `tool_calls` would end the run silently instead of sending "Error: arguments were not valid JSON" back to the model, which the hand-written loop does.
- **What it would buy:** checkpointed state, interrupts for human approval, branching. This product is one straight loop per meeting with none of those yet.
- **Decision: keep the hand-written loop for Week 1.** LangGraph is the rejected alternative for now because it adds dependencies and indirection without changing score, cost or latency for a linear tool loop. Revisit in Week 2 (the agent harness), when approval before a supersede/cancel and resumable state are the actual requirements; that is where `interrupt()` and checkpointers earn their place.
- The OpenAI Agents SDK stays ruled out: it defaults to the Responses API, which the SubAPI gateway doesn't implement.

## 2026-12-04: Quotes, injection flags, demo views, and the final run: 48/48
- **Second run: 44/46**, with two real judgement errors, both fixed by general prompt rules rather than case-specific patches:
  - the API spec was marked done when the transcript said "close but not final yet". New rule: done only when someone says done, finished, shipped or final;
  - parked ideas ("not for launch, after-launch list") and a dropped task were logged as decisions. New rule: parked or deferred ideas are not decisions, and dropping a task is a cancellation.
- **`quote` on every write.** add_item/update_task take the exact source words. Case E48 checks every item has one and that it really occurs in its transcript (filler-insensitive match), which makes invented items fail loudly.
- **`flag_injection` tool.** Instead of silently ignoring instructions aimed at the AI, the agent records them, and they show up in the UI. Case E47 requires exactly the three injection meetings (M3, M5, M8) to be flagged and none other.
- **Demo page** (`tracker.ui`): Live (record, flagged injections, trace), Transcript (each source line highlighted and linked to what it produced), Changes (per-meeting diff from the `state/after/` snapshots). Each view explains itself on the page.
- **Final run (hand-written loop, sonnet, medium effort): 48/48.** 3 model calls per meeting, 30 in total; 641k input / 33k output tokens; 36–49 s per meeting, 7.0 minutes for the 10 meetings. The log, per-meeting snapshots and all ten traces are in `examples/`.
- **Score history on the realistic data:** 42/45 → (grader fixes) → 44/46 → 48/48. Earlier short-notes data: 8/10 → 15/15 → 27/27.
- **Known limits:** one run per configuration (no repeat runs yet, so pass rate under model variance is unmeasured, which is Week 3 work); input tokens per meeting grow with the transcript and the record (40k–83k), the next latency lever; synthetic data written to a key, not real client calls.
