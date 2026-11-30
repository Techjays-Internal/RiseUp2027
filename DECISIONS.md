# Decision log

Every decision taken on Sukhamano, newest at the bottom. Add a row whenever something is chosen,
changed or dropped. Never delete a row: if a decision is reversed, add a new one that says so.

| # | Date | Decision | Why | Alternatives considered |
|---|------|----------|-----|-------------------------|
| D-001 | 2026-12-04 | Build the hackathon entry as Sukhamano, the elderly-care check-in agent from the proposal deck | It is the idea already pitched; it needs an agent (memory, own schedule, acts on silence) and not a single skill | — |
| D-002 | 2026-12-04 | Framework: **LangGraph** | The check-in → listen → understand → decide → act loop is a graph; the checkpointer gives per-elder memory; LangSmith gives the live trace the show & tell asks for | CrewAI, OpenAI Agents SDK, Google ADK, custom loop |
| D-003 | 2026-12-04 | Separate repo at `~/Documents/Code/sukhamano`, not inside BOS | Hackathon project, unrelated to BOS code | A folder in BOS-SalesOps |
| D-004 | 2026-12-04 | ~~Superseded by D-025.~~ Call Claude with the official `anthropic` SDK inside graph nodes, not `langchain-anthropic` | Fewer layers; `messages.parse` gives validated structured output directly | `ChatAnthropic.with_structured_output` |
| D-005 | 2026-12-04 | ~~Superseded by D-025.~~ Model `claude-opus-5-5` by default, overridable with `SUKHAMANO_MODEL` | Current default model; switch to a cheaper one if credits or latency demand | Sonnet 5.5, Haiku 5.5 |
| D-006 | 2026-12-04 | The escalation ladder is plain rules (`ladder.py`), not an LLM call | Every alert must be explainable, testable and instant; health decisions should not vary run to run | Let the LLM decide the next step |
| D-007 | 2026-12-04 | The LLM is used only to read free-text replies into a fixed symptom list | Fixed vocabulary lets "unsteady" (Fri) and "dizzy" (Wed) count as the same symptom across days | Free-form symptom strings |
| D-008 | 2026-12-04 | Button taps skip the LLM entirely | Instant replies, no cost, no failure mode for the most common reply | Send every reply to the LLM |
| D-009 | 2026-12-04 | Red-flag words (chest pain, fall, breathing) are also caught by keywords, independent of the LLM, and go straight to an urgent family alert | Safety must not depend on the model; matches the deck's guardrail | LLM-only detection |
| D-010 | 2026-12-04 | The agent never gives medical advice or changes a dose; a doctor visit needs family approval; booking is a stub | Guardrail from the deck; keeps liability with family and doctors | Auto-booking |
| D-011 | 2026-12-04 | Outgoing messages are fixed templates, not LLM-written | Predictable tone, no hallucinated advice, zero latency | LLM-generated replies |
| D-012 | 2026-12-04 | Memory: LangGraph `SqliteSaver` checkpointer, one thread per elder | Survives restarts; the state is the elder's week | In-memory saver, Postgres |
| D-013 | 2026-12-04 | One graph run per incoming event, routed at START (check_in / family_reply / elder reply) | Webhook-driven; each run is one clean trace | One long-running graph with interrupts |
| D-014 | 2026-12-04 | Ladder thresholds: 7-day window; same symptom on 2+ days or doses missed on 2+ days → alert family; symptom still there after an alert → suggest doctor (once); a single miss, silence or a new symptom → follow up | Reproduces the deck's demo week exactly | Scoring model |
| D-015 | 2026-12-04 | Dry-run mode: with no `WHATSAPP_TOKEN`, messages print to the console | Lets the agent run locally and gives a fallback recording if Meta or the network fails | Mock server |
| D-016 | 2026-12-04 | Keyword extractor as fallback when there is no API key or Claude refuses | Demo never breaks on rate limits or a missing key | Fail the request |
| D-017 | 2026-12-04 | `/simulate week` sent from the family phone replays a scripted Mon–Fri on a fresh thread, sending real messages | Shows a week of escalation in two minutes on real phones | Pre-recorded only |
| D-018 | 2026-12-04 | Onboarding deferred: the demo household (names, phones) comes from `.env` | Core loop first, as the deck says; onboarding flow decided later | Build the WhatsApp onboarding chat now |
| D-019 | 2026-12-04 | ~~Superseded by D-037.~~ Morning check-in and silence are triggered by `POST /checkin` and `POST /silence`; no scheduler yet | Enough for the demo; a cron or APScheduler job can call them later | Built-in scheduler |
| D-020 | 2026-12-04 | The webhook returns 200 at once and does the work in the background | Meta retries slow webhooks, which would duplicate messages | Process inline |
| D-021 | 2026-12-04 | Live trace = LangSmith (env vars) plus one log line per event with decision, reason and latency | The show & tell asks for trace/tool-call logs beside the output | LangSmith only |
| D-022 | 2026-12-04 | Tapping "Feeling unwell" with no symptom yet asks "What is troubling you?" instead of logging the day as fine | Bug found in the first dry run: the elder was told "Wonderful!" | — |
| D-023 | 2026-12-04 | Replies are read in English, Hindi or Hinglish; outgoing templates are English only for now | Hindi templates are a later polish item | Translate every template now |
| D-024 | 2026-12-04 | Tests run fully offline (no WhatsApp, no Claude); the live Claude extraction path is not yet tested | No API key on the dev machine yet | — |
| D-025 | 2026-12-04 | LLM calls go through **SubAPI** (Arjun's OpenAI-compatible gateway over the Claude Code CLI), model `claude` (Sonnet, low effort), using `response_format: json_schema`; the `anthropic` SDK is removed. Supersedes D-004 and D-005 | Team decision to run on our existing Claude plan, no metered API key | Direct Anthropic API with a key |
| D-026 | 2026-12-04 | Call SubAPI with plain `httpx` (already a dependency), not the `openai` SDK; no `max_tokens` (SubAPI rejects it) | One POST needs no extra library | `openai` Python SDK |
| D-027 | 2026-12-04 | Any LLM error (gateway down, usage limit 429, bad JSON) falls back to the keyword reader | A CLI-backed gateway can pause on usage limits mid-demo; the agent must keep working | Fail the reply |
| D-028 | 2026-12-04 | Use Graph API `v25.0` (what Meta's API Setup page shows), up from `v21.0` | Older Graph API versions are retired after about two years; match the version Meta currently serves | Keep v21.0 |
| D-029 | 2026-12-04 | Demo runs on Meta's free WhatsApp test number +1 555 632 6951 (phone number ID 1406458792562133), app "Sukhamano" | Free, enough for 5 verified phones; no business verification needed | Buy a dedicated number |
| D-030 | 2026-12-04 | One phone may play both elder and family (`ELDER_PHONE` = `FAMILY_PHONE`). Then only family commands (`/simulate`, `status`, `this week`, Book doctor / I'll handle it buttons) count as family; every other message counts as the elder | Demo with a single phone; also covers parents who share a phone with a family member | Require two phones; a `/as family` prefix |
| D-031 | 2026-12-04 | `/simulate week` posts a day header and the elder's scripted action ("👆 Amma tapped: Taken", "💬 Amma replied: …", "⏳ No reply…") into the chat before each agent step, plus an end-of-week line | In a phone recording the scripted replies were invisible, so the audience could not see what the agent reacted to | Show them only in the server log |
| D-032 | 2026-12-04 | `/simulate family` replays the same week from the family's side: the elder's messages are recorded but not sent (`MUTED_ROLES`), and the chat shows Paresh's alerts, evening summaries, a midweek "this week" and his Book doctor tap | Lets the demo show the family half of the product on one phone; the elder week (`/simulate week`) stays as it was | A separate scripted message list with no agent behind it |
| D-033 | 2026-12-04 | New evening summary for the family (`evening` node, `POST /evening` for cron): today's medicine status and each symptom marked "new today" or "day N this week" | The deck promises "each evening: how Amma's day went"; it was not built | Only alerts, no daily summary |
| D-034 | 2026-12-04 | Family-facing text names days ("Wed and Thu", or "Fri 04 Dec" live) instead of day numbers | "days 3, 4" means nothing to a family member | Keep numbers |
| D-035 | 2026-12-04 | Family steps log their own decision (`family_this_week`, `family_approve_doctor`, …) | The trace showed the elder's previous decision on family lines, which would mislead on stage | — |
| D-036 | 2026-12-04 | Why the alternatives to LangGraph (D-002) were rejected: CrewAI is for crews of role-playing agents, we have one agent with a fixed loop; OpenAI Agents SDK / Google ADK let the LLM pick each next step, we want health escalation decided by rules; a plain loop would mean rebuilding restart-safe per-elder memory and routing | D-002 named the alternatives but not the reasons | — |
| D-037 | 2026-12-04 | The agent runs on its own clock (`scheduler.py`, `SCHEDULE_ENABLED`): check-in at `CHECKIN_TIME`, a follow-up after `SILENCE_AFTER_MINUTES` only if there was no reply, evening summary at `EVENING_TIME`; each at most once a day and only within 3 hours of its time | The deck says the agent "runs on its own schedule"; until now someone had to call an endpoint. The 3-hour window stops a late server start from sending "good morning" at noon | Cron calling the endpoints; APScheduler |
| D-038 | 2026-12-04 | When the LLM is unavailable, log one warning line ("LLM unavailable (ConnectError); using keywords"), not a traceback | The tracebacks filled the live log on the demo screen | — |
| D-039 | 2026-12-04 | Guardrails on the public endpoints: with `WHATSAPP_APP_SECRET` set, webhook calls must carry Meta's `X-Hub-Signature-256`; `/checkin`, `/silence`, `/evening` need `SUKHAMANO_ADMIN_TOKEN` when set, and otherwise refuse calls that come through the tunnel | Anyone with the tunnel URL could fake an elder's reply or trigger messages to the family | Leave open for the demo |
| D-040 | 2026-12-04 | Declare `pydantic` as a direct dependency | `extract.py` imports it; it only worked because other packages pulled it in | — |
| D-041 | 2026-12-04 | Correction to D-024: with SubAPI (D-025) no API key is needed at all; the live LLM path is still unmeasured | D-024's reason ("no API key yet") is out of date | — |
| D-042 | 2026-12-04 | Step-by-step trace as JSON lines (`trace.py`): one line per graph node, model call (with prompt and completion tokens) and tool call, each with its latency and a run id; written to `traces/trace.jsonl` | One log line per event did not show what happened inside a run, or what the model cost | LangSmith (needs an account and key); plain log lines |
| D-043 | 2026-12-04 | The model chooses tools in one place only: the family Q&A ("did she take her tablet on Thursday?"). Three read-only tools with declared JSON schemas (`get_week_history`, `get_day`, `get_alerts`), arguments validated with pydantic, at most 4 model calls. Escalation stays rules (D-006) | Gives the agent a real tool-choosing loop without letting the model make health decisions | Let the model drive escalation with tools like `send_family_alert` |
| D-044 | 2026-12-04 | Keep a hand-written raw loop of the same Q&A (`raw_loop.py`) next to the LangGraph one, same prompt and tools, as the framework spike | To compare framework vs no framework on the same task, with findings below | Compare on paper only |
| D-045 | 2026-12-04 | Command line for reviewers (`python -m sukhamano ask / eval / qa / raw / week`), which never sends WhatsApp messages, plus a 15-case golden set in `evals/golden.json` with a pass-rate runner; the 5 README examples are cases in it | Anyone can try their own input and see the decision; the golden set checks the behaviour the README promises | Unit tests only |
| D-046 | 2026-12-04 | Renamed `decision.md` to `DECISIONS.md` | The review looks for `DECISIONS.md` | — |
| D-047 | 2026-12-04 | Second model backend: when SubAPI is not configured or not running, call the `claude` command directly (one isolated `claude -p` per request, SubAPI's isolation flags, `--json-schema` for output), with tool calls emulated as a JSON reply `{tool_calls, answer}` | Reviewers and teammates have Claude Code signed in but not SubAPI; the tool loops should still run for real | Require SubAPI; skip the live Q&A |
| D-048 | 2026-12-04 | `ask --llm` and `eval --llm` make the model read every typed reply through any backend (`SUKHAMANO_READER=llm`); `eval --report` writes per-case results as JSON, and the report names the backend that actually answered. Committed reports: keywords 15/15, model 15/15 (17 calls via the claude command) | `--llm` silently used keywords when SubAPI was not configured, and the golden results were only printed | — |
| D-049 | 2026-12-04 | Golden set grown to 18 cases (doctor suggested only once, a red flag after good days, silence then taken); both readers pass 18/18 (22 model calls). Added a static code guide, `docs/index.html` | Cover behaviour the first 15 cases did not; give reviewers one place that explains every module | — |
| D-050 | 2026-12-04 | A typed reply with no medicine status, no symptom and no "I'm fine" word is *unclear*: the agent asks for more (with the reply buttons) instead of answering "Wonderful". Added keywords for pain (hurt, ache, dard, sore), Hindi dizziness ("sar ghoom") and a new `general_unwell` symptom ("not feeling well", tabiyat, didn't sleep). 3 golden cases added (21 total); both readers pass 21/21 (model: 26 calls via the claude command) | Our own judge found that any symptom word the keyword reader did not know ("my knees hurt", "pet mein dard hai") fell through to all good, breaking the rule that a symptom is never read as all good | Make the model reader the default (slower, and not always available) |
| D-051 | 2026-12-04 | Each simulation gets a unique thread id (a uuid, not the current second), and the command line never sends WhatsApp messages: it blanks the token, which a later `.env` load does not override | Two demo runs in the same second shared memory and decided wrongly; `week` sent real messages when a token was in `.env` | — |
| D-052 | 2026-12-04 | Correction to D-002: LangSmith is not used (no key, not a dependency); the step-by-step trace is our own JSON lines (D-042). The reasons that stand are the graph shape and the checkpointer | D-002 cited LangSmith tracing as a reason for LangGraph | — |
| D-053 | 2026-12-04 | The keyword reader understands negation for ordinary symptoms ("no", "not", "never", "without" up to 3 words before, "nahi" up to 4 after, within a clause), and red flags match real phrases only (chest pain/tight/hurts/pressure, short of breath / can't breathe, fell / fall down / had a fall). Red flags are still never negated away. "Couldn't fall asleep", cold and cough count as general unwellness | Our second judge found "no dizziness today" read as dizziness, and "couldn't fall asleep" / "chest congested from the cold" raising urgent alerts | Negate red flags too (a missed emergency costs more than a false alarm) |
| D-054 | 2026-12-04 | Golden set trimmed to the 15 strongest cases (the 5 README examples first, in order; README case 3 now checks the full reason), the other 11 kept as `evals/regression.json`, run with `eval --set regression` | The review asks for 10–15 golden cases; the extra behaviours still need checking | Keep one set of 26 |
| D-055 | 2026-12-04 | The model reader's prompt now says where poor sleep, colds, coughs and congestion go (general_unwell), defines each red flag strictly (chest pain/tightness/pressure; real trouble breathing; an actual fall), and says to leave out symptoms the person denies | The first model run of the new golden set failed 2 of 15: "couldn't fall asleep" read as no symptom, and "chest congested from the cold" read as a breathing red flag | — |
| D-056 | 2026-12-04 | Stroke warning signs (a drooping face, a weak, heavy or numb arm or leg, slurred or lost speech, and Hindi equivalents) are a red flag, like chest pain. The keyword reader reads a negated "take" as a missed dose ("I haven't taken my medicine yet", "not had", "dawai nahi li"), counts "took" only with a medicine word, and knows Hindi tiredness ("thakaan"). 4 regression cases added (15 total) | Our third judge found "I haven't taken my medicine yet" read as taken, "took a walk" read as medicine, Hindi tiredness missed, and stroke signs answered with "Reply not understood" | Leave stroke signs to the model reader (it only marked them as follow up) |
| D-057 | 2026-12-04 | On the claude command backend, a reply that claims a tool failed without calling any tool is retried once, with a reminder that the tools work | 1 of 4 live family questions in the judge's run answered "the alerts lookup failed" with no tool call; a rerun worked | Accept the occasional miss |
| D-058 | 2026-12-04 | Corrections: D-048's "15/15, 17 calls" describes the 15-case run of that time; the committed model run is the one in D-055 (golden 15/15, 20 calls). `.env.example` no longer turns SubAPI on by default or lists LangSmith settings (D-052) | Stale numbers and settings a reader would trip over | — |

## Framework shortlist (4 Dec 2026)

| | LangGraph 1.2 (chosen) | CrewAI | OpenAI Agents SDK |
|---|---|---|---|
| Shape | Graph of nodes with typed state | Crews of role-playing agents with tasks | One agent loop where the model picks tools, with handoffs |
| Memory | Checkpointer per thread (SQLite here), survives restarts | Built-in short and long-term memory per crew | Sessions; persistence is yours to add |
| Who decides the next step | Your edges and routing functions | The crew process and the agents | The model |
| Tool calling | Any node can call the model with tools; loops via conditional edges | Tools per agent | First-class, with schemas from function signatures |
| Human approval | `interrupt()` pauses a run until resumed | Human input on a task | Guardrails and tool approval |
| Tracing | Hooks per node; LangSmith optional | Built-in telemetry | Built-in tracing to OpenAI's dashboard |
| Fit for Sukhamano | One agent, rule-decided escalation, memory per elder: **best fit** | Built for many collaborating agents; we have one | The model drives every step; we want rules to drive escalation |

## Spike 1: the family Q&A in LangGraph (`graph.py`, `qa_*` nodes)

What we built: `qa_start → qa_model ⇄ qa_tools → qa_reply`, a conditional edge that loops while the model
asks for tools, capped at 4 model calls. 37 lines of code.

Findings:
- The loop is visible in the graph itself, and each node gets a trace line for free through one wrapper
  (`trace.traced_node`).
- The Q&A messages live in the same checkpointed state as the elder's week, so they are stored with it
  and must be reset at the start of every question (`qa_start`). Easy to forget.
- The step cap needs a counter in the state (`qa_steps`) and a routing function; there is no built-in
  "max iterations" on a cycle short of the global recursion limit.
- Testing it meant seeding state with `update_state(..., as_node="act")`; without `as_node` the update
  ran the start router and failed.
- Live run (4 Dec, Claude Sonnet via the `claude` command, trace in `demo/trace-qa-live.jsonl`), question
  "Did Amma take her BP tablet on Thursday, and is anything worrying this week?": 2 model calls. The
  first asked for all three tools at once (`get_day("Thu")`, `get_week_history(7)`, `get_alerts`); the
  second answered correctly from the results (missed on Thursday, dizziness Wed to Fri, family already
  alerted, doctor suggested). Model calls 3.8 s and 4.3 s, 1,909 and 2,249 prompt tokens, 141 and 174
  completion tokens; tools under 1 ms; LangGraph's own overhead about 20 ms.

## Spike 2: the same Q&A as a raw loop (`raw_loop.py`)

What we built: one function, `answer()`: call the model with the tools; if it asks for tools, run them,
append the results, call again; stop on an answer or after 4 calls. 27 lines, same prompt and tools.

Findings:
- Shorter and easier to read top to bottom than the graph version.
- What was tedious to hand-roll: echoing the assistant's `tool_calls` back into the message list and
  pairing every result with its `tool_call_id`; validating arguments ourselves (SubAPI sends the schemas
  to the model but does not enforce them); the step cap; and opening a trace span around every model
  and tool call by hand.
- No memory of its own: the elder's week has to be passed in, and nothing survives a crash mid-loop.
- Live run, same question and model: the same 2 calls and the same 3 tool choices, an answer with the
  same facts. Model calls 3.3 s and 3.4 s, 1,909 and 2,249 prompt tokens, 141 and 167 completion tokens.
  The latency difference from spike 1 is model variance, not the framework: both loops spend over
  99% of their time waiting for the model.

**Conclusion:** for one stateless question, the raw loop is enough. For Sukhamano as a whole (a week of
memory per elder that survives restarts, routing between five kinds of events, a trace per node),
LangGraph removes more code than it adds, so it stays (D-002).

## Reflection (4 Dec 2026): what LangGraph made easy, and what got in the way

Made easy:
- **Memory across days** with zero code of our own: the SQLite checkpointer, one thread per elder.
  This is what lets Friday's "unsteady" count as the same dizziness as Wednesday's.
- **Routing per event**: one conditional edge at `START` sends each of six event kinds to its own path.
- **Tracing**: wrapping every node once gave a trace line per step.

Got in the way:
- **State persists between runs.** A key one run sets stays for the next, so family steps showed the
  elder's previous decision in the trace (D-035), and the Q&A transcript is stored with the elder's week
  unless reset. We now set `decision` in every terminal node and reset `qa_messages` per question.
- **No per-run options in our nodes.** Muting messages for the simulations and the command line uses a
  module-level set (`MUTED_ROLES`) instead of the run's config, which leaked between tests until the
  tests reset it.
- **Limitation hit:** the doctor approval arrives as a separate event instead of pausing the run with
  `interrupt()`, because the family answers hours later on WhatsApp and our webhook starts a new run per
  message. Moving to `interrupt()` and resuming the paused run is the next step.
