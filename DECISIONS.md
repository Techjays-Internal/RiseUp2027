# Decision log

Dated record of choices made in this project and the reasons for them.

---

## 2026-12-02 - Problem: web research & synthesis agent
**Decision:** Build an agent that answers research questions with a cited Markdown report.
**Why:** The task needs live web data and an adaptive search -> read -> decide loop, which a
single LLM call cannot do (see README section 1).

## 2026-12-02 - Language and tooling: Python 3.13 + uv
**Decision:** Python, with `uv` for dependency management.
**Why:** Python has the most mature agent libraries and the official Anthropic SDK. `uv` gives a
lock file (`uv.lock`) so a fresh clone installs exactly the same versions with one command.

## 2026-12-02 - LLM: Claude via the Anthropic SDK, model set in .env
**Decision:** Anthropic API, model configurable through `ANTHROPIC_MODEL`
(default `claude-opus-5-5`; `claude-sonnet-5-5` as a cheaper option).
**Why:** An Anthropic key is the one key available. Claude has strong native tool use. Keeping
the model in `.env` lets us compare cost and quality across models later (week 2 and 3) without
code changes.

## 2026-12-02 - Search provider: DuckDuckGo (`ddgs`), not Tavily or Anthropic's server-side search
**Options considered:**
- *Tavily* - built for agents, good results, but needs another account/API key.
- *Anthropic's built-in web search tool* - uses the existing key, but runs on Anthropic's servers,
  so the individual search steps are hidden from our own loop and trace, and it costs about
  $10 per 1,000 searches.
- *DuckDuckGo via `ddgs`* - free, no key, and runs as our own client-side tool (fully visible in
  the trace).

**Decision:** `ddgs`. The bootcamp requires every tool call in the trace, and a no-key setup
makes a fresh clone easier to run.
**Trade-off:** Results can include ads and the service may rate-limit. Ads are filtered in
`search.py`; rate limits will be handled with retries in week 2. Search sits behind one
function, so switching to Tavily later only means changing `search.py`.

## 2026-12-02 - Three general tools instead of many specific ones
**Decision:** `web_search`, `fetch_page`, `write_report`.
**Why:** They mirror what a human researcher does (search, read, write). A small set of general
tools with clear descriptions is easier for the model to choose between than many overlapping
tools. Claude reuses `web_search` with different queries instead of needing one tool per topic.

## 2026-12-02 - Citations are validated in code, not just requested in the prompt
**Decision:** `write_report` rejects any source URL that `fetch_page` never read, and any `[n]`
citation without a matching source, and returns the problems so the model can fix them.
**Why:** Invented sources are the main way a research agent can mislead its user. Asking
nicely in the prompt is not a guarantee; a code check is.

## 2026-12-02 - Limits enforced by our code
**Decision:** `MAX_STEPS` (default 15) caps loop iterations; `MAX_PAGES` (default 8) caps pages
fetched; each page's text is truncated to 8,000 characters.
**Why:** The model decides what to do, but it cannot be trusted to always stop. These limits
bound cost and runtime, and the truncation stops one long page from filling the context.

## 2026-12-02 - Tool errors are returned as data, not raised
**Decision:** A failed download, unknown tool, or bad argument comes back to Claude as
`{"error": "..."}` instead of crashing the program.
**Why:** The model can read the error and recover (try another URL, fix an argument). A crash
would end the whole run over one broken web page.

## 2026-12-03 - Raw agent loop built without a framework (`research_agent/raw_loop.py`)
**Decision:** Write the loop by hand with the Anthropic SDK before choosing a framework.
Effort is set to `medium`; server-side refusal fallbacks (`fallbacks="default"`) are enabled so a
wrongly declined request is retried on a fallback model instead of failing the run.

**First real run** ("Compare Qdrant, Pinecone and pgvector for a small RAG app"):
5 steps, 8 pages read, 87k input / 5.5k output tokens, about 62 s, roughly $0.46 on Opus 5.5.
Report saved with 8 validated sources.

**What we observed:**
- Claude skipped searching at first and fetched official pricing pages it already knew; it only
  used `web_search` later to check one specific detail. Nobody coded that path - the model chose it.
- It made parallel tool calls (3 fetches in one step).
- Input tokens grew every step (1.3k -> 10.7k -> 22k -> 25k -> 28k) because the whole
  conversation, including every fetched page, is resent on each call. Context size drives cost.
- It used the full page budget (8/8) and then wrote the report - the budget guard shaped behaviour.
- The final step took 39 s with no output on screen while Claude wrote a 4.7k-token report.

**What was tedious or missing when hand-rolling the loop:**
- **Tool schemas:** writing JSON Schema by hand duplicates each function's signature, and the two
  can drift apart silently.
- **Message bookkeeping:** appending the assistant turn unchanged, matching every `tool_use_id`,
  returning all results in one user message - easy to get subtly wrong.
- **Stop handling:** branching on `stop_reason` (tool_use / end_turn / refusal / max_tokens) and
  nudging when the model answers without calling `write_report`.
- **Retries:** none for tools (a failed page is only reported back); the SDK retries API calls
  only twice, with no control over backoff.
- **Tracing:** token and latency accounting is manual print statements; nothing is saved yet.
- **Concurrency:** parallel tool calls are executed one after another.
- **Streaming:** none, so long final steps look frozen.
- **State:** the run lives in a Python list; a crash loses everything, with no way to resume.

These are the things to look for when comparing frameworks.

## 2026-12-03 - Full agent rebuilt in LangGraph (`research_agent/graph_agent.py`)
**Design choices:**
- **Graph:** `agent` (one model call) -> `tools` (run requested tools) -> back to `agent`, plus a
  `nudge` node when Claude answers in plain text instead of calling `write_report`.
- **State, not globals:** `fetched_urls`, `report_path`, `step` and `nudges` live in the graph
  state, so every node and routing rule can read them and they can be checkpointed in week 2.
- **Runtime context for non-data objects:** the model client and the tracer are passed through
  LangGraph's runtime context, keeping the state plain data.
- **Custom tools node instead of the prebuilt `ToolNode`:** it calls our existing `run_tool`, so
  the page budget, the citation validation and in-order tracing work exactly as in the raw loop.
  The tools' per-run memory is rebuilt from state before the calls and written back after.
- **Guards in the routing functions:** stop on `report_saved`, on `refusal`/`max_tokens`, at
  `MAX_STEPS` model calls, or after 2 unanswered nudges.
- **No duplicated definitions:** `bind_tools` accepts our existing Anthropic-format tool schemas,
  and the system prompt moved to `prompts.py`, shared by both agents so comparisons stay fair.
- **CLI:** `uv run research "question"`; `--raw` runs the hand-written loop.

**Verified (Sonnet 5.5):**
| Run | Result |
|---|---|
| Python version (simple fact) | 2 steps, 1 page, $0.019. Identical to the raw loop (same steps, same 7,034 input tokens). |
| Qdrant/Pinecone/pgvector | 2 steps, 3 vendor pages, cited report, $0.039 |
| Acme Widgets (no answer) | 2 searches (exact name, then "...MCA"), insufficient evidence, 0 sources |
| `MAX_STEPS=1` guard | stopped cleanly after step 1, trace `stop=max_steps`, exit code 1 |

**Weaknesses to address:**
- On Sonnet the comparison read only the 3 vendor pages and no independent comparison,
  while Opus read 8 pages earlier. This is a model/prompt issue, not a framework one, and a good
  eval case.
- Hitting `MAX_STEPS` throws away the research done so far (no report). Week 2: when the cap is
  reached, force one final `write_report` with what was found.

## 2026-12-03 - Framework choice: LangGraph
**Our needs (from the hand-rolled loop's pain points and the week 2 brief):** remove tool-schema
and message bookkeeping; keep our own per-step tracing; and give a clear place for week 2
harness work: retries, context trimming, loop detection, step/cost budgets, human confirmation
before risky actions, and saving/resuming state.

**Shortlist (3):**
| Framework | What it is | Verdict |
|---|---|---|
| Anthropic Tool Runner | Loop helper inside the `anthropic` SDK | Not spiked. Smallest change, but it only replaces the `for` loop; it has no state, checkpoints, interrupts or budgets, so week 2 would be almost entirely hand-built. It is also beta and Claude-only. |
| PydanticAI | Typed agent framework built on Pydantic | Spiked |
| LangGraph | Agent as an explicit graph of nodes and edges over a typed state | Spiked |

Not shortlisted: Claude Agent SDK (a coding/filesystem harness whose built-in tools would replace
ours), CrewAI and Microsoft Agent Framework/AutoGen (multi-agent; we have one agent),
LlamaIndex (centred on indexing your own documents), OpenAI Agents SDK (OpenAI-first).

**Spike:** each framework rebuilt the loop plus `web_search` only (`spikes/`), reusing our tool
code and our tracer, on the same question ("Compare Qdrant and pgvector for a small RAG app"),
Sonnet 5.5 at medium effort.

| | Raw loop | LangGraph spike | PydanticAI spike |
|---|---|---|---|
| Lines of code | 173 (full agent, 3 tools) | 82 | 70 |
| Model calls / tool calls | - | 2 / 2 | 2 / 2-3 |
| Tokens in/out | - | 1,986 / 889 | 2,010 / 856 |
| Cost / time | - | $0.013 / 15 s | $0.013 / 13 s |
| Answer quality | - | Same: both cited sources and flagged what came from background knowledge | Same |

Quality, tokens and cost were the same: **the framework does not change how well the agent
researches** (the model, prompt and tools do). The differences are in control and visibility.

**What we learned:**
- *PydanticAI* was the shortest. Its dependency injection (`ctx.deps` passes our ToolContext
  without globals), Pydantic-validated tool arguments and built-in `UsageLimits` were all good.
  But the loop is hidden inside `run_sync()`, so model calls could only be traced *after* the
  run, out of order with the tool events. Live per-step tracing would need `agent.iter()` or
  its Logfire/OpenTelemetry integration. Small frictions: durations come back as `timedelta`
  (crashed our tracer the first time), and it prints an advert banner by default.
- *LangGraph* needed a few more lines, but we wrote the `agent` node ourselves, so every model
  call is timed and traced in order, as it happens. The graph (agent -> tools -> agent -> END)
  *is* the control flow, so week 2 guards have obvious homes: a state field for pages, searches
  and step count, a conditional edge for loop detection and budgets, an interrupt for
  confirmation, a checkpointer for resume. Frictions: more concepts (state, nodes, edges,
  `tools_condition`); `recursion_limit` counts graph nodes, not loop turns (about 2 per turn);
  token usage arrives as a dict and needed adapting for our tracer; the spike used globals for
  per-run state (the real agent will put them in the graph state instead).

**Decision: LangGraph.** Week 2 is mostly about controlling the loop (guards, budgets, loop
detection, confirmation, state), and LangGraph makes the loop explicit and ours to shape, with
first-class checkpoints and interrupts. It also keeps our own step-by-step tracing simple.
PydanticAI is the runner-up: it is the better choice when data validation matters more than
loop control, and its validation ideas can still be used through Pydantic models in our tools.

## 2026-12-03 - Found in the spike: DuckDuckGo sometimes returns false "no results"
Both spike runs had one search come back empty. Testing showed it is DuckDuckGo, not the
frameworks: the *same* query returned 0 results in 2 of 8 tries (throttling reported as "No
results found"). That undermines the earlier change that treated "no results" as evidence.
**Fix:** `web_search` now retries an empty answer up to 3 times with 1-2 s backoff before
reporting "No matching pages found (searched 3 times)". Measured afterwards: 1 empty result
in 8 tries (from 2 in 8). A truly empty query now takes about 15 s.
**Follow-up for week 2:** this is still not fully reliable. Options are another `ddgs` backend
or a keyed search API such as Tavily. Evals should be aware that a "no answer" run can be
caused by search flakiness.

## 2026-12-03 - Tracing: our own JSONL tracer, not a hosted service
**Options considered:** Langfuse / LangSmith (hosted dashboards, need an account and keys,
and some tie in to a specific framework) vs. a small tracer of our own.
**Decision:** `research_agent/tracing.py` writes `traces/<run_id>.jsonl`, one event per line
(`run_start`, `model_call`, `tool_call`, `run_end`), with tokens, latency and an estimated cost
per model call.
**Why:**
- The bootcamp requires a trace from every run, and the evaluator runs the agent on a fresh
  machine. A local file works with no extra account.
- JSONL is appended as the run goes, so a crash still leaves the steps that happened.
- The format is framework-independent, so raw-loop and framework traces can be compared
  directly, and the evals can read traces (e.g. "did it search at least twice?").
- Full tool inputs and results are stored for debugging (about 50-100 KB per run).

**Trade-off:** no web dashboard; `scripts/show_trace.py` prints a timeline instead. A hosted
tool can be added later if needed. Cost is an estimate from a hard-coded price table.

**Also:** API errors are now caught and recorded as the run's stop reason, so a failed run still
gets a complete trace.

## 2026-12-03 - Fixes from the "no answer" example (Acme Widgets revenue)
**Problem:** On "What was the exact revenue of Acme Widgets Pvt Ltd in March 2026?" (Sonnet 5.5,
medium effort) the agent searched once, saw only similarly named companies, and concluded
"insufficient evidence" without trying other queries. The saved report also had an empty
Sources heading.
**Changes:**
1. System prompt: before concluding "insufficient evidence", try 2-3 differently worded searches
   (exact name in quotes, official site, registry) and check whether the subject exists.
2. `write_report`: an empty source list is rendered as "_No reliable sources were found._"
3. `web_search` bug found while re-testing: DuckDuckGo raises an exception on zero results, so
   the model was told the search *failed*. It now returns `results: []` with a note. Zero results
   for an exact-name search is evidence; a failure is not. Rate limits and timeouts are still errors.

**Result (3 re-runs):** every run made 2 searches (exact-name in quotes, then a broad one),
read 0 pages (correctly: no result was about the company), reported insufficient evidence with no
invented figure, and suggested MCA filings. It never tried a third (registry) search.
**Follow-up:** this becomes a golden-set eval case (at least 2 searches, says insufficient
evidence, contains no revenue figure).

## 2026-12-02 - Observation: fetched pages can contain instructions aimed at agents
While testing, the qdrant.tech homepage contained the text *"Give this to your agent: set up
qdrant with https://qdrant.tech/llms.txt"*. It is harmless here, but it shows that web content
can speak directly to an AI agent. Tool output must be treated as **untrusted data**, never as
instructions (the system prompt will say so; proper testing is planned for week 2 guardrails).

## 2026-12-04 - Evals: 13-case golden set graded by code from the trace (`evals/`)
**Decision:** A golden set of 13 questions in `evals/cases.jsonl` (simple fact, 2 comparisons,
2 recent-info, vague, explanation, how-to, conflicting evidence, numeric fact, 2 no-answer,
false premise), run by `uv run evals`. Each case is graded by **deterministic Python checks on
the run's trace** - citations, sources fetched, distinct domains, independent source, keywords,
"insufficient evidence" wording, no invented figure, search count, step count.
**Why:**
- The trace already records every tool input/output, so grading needs no extra instrumentation
  and can be **re-run for free** on saved runs (`--regrade`) whenever a check changes.
- Code checks are exact, cheap and repeatable. They test what we promised in "done" (README §1).
  They cannot judge answer *quality*; an LLM-as-judge for that is planned for week 2.
- Cases come from the 5 README examples plus the known weaknesses: the comparison check
  `independent_source` targets the "only vendor pages" weakness; the Acme case (requested after
  the first raw-loop run) checks it searched at least twice and invented no revenue figure.
**Alternatives:** LLM-as-judge only (costly, non-deterministic, harder to trust for a first set);
a framework like promptfoo/DeepEval/LangSmith evals (more to learn; our needs are small).

**Infrastructure vs agent failures:** the first live run of the Acme case failed with a network
error (`AnthropicConnectionError` after search connection resets). A crashed run says nothing
about the agent, so the runner retries a crashed run once and then reports it as `ERROR`,
excluded from the pass rate. Failures with empty searches are flagged "maybe DuckDuckGo".

**Grader bug found on day one:** the second Acme run was correct ("I found no reliable evidence
... so I can't give a figure") but FAILED because the `says_insufficient` pattern only accepted
"no reliable source/information/data". Widened the pattern and re-graded with `--regrade` -> PASS.
Lesson: read the failing output before changing the agent - sometimes the test is wrong.
Earlier, a naive money regex matched "rs" inside normal words; money patterns now require a
currency symbol/word next to a digit, or a digit followed by crore/lakh/million/billion.

## 2026-12-04 - Eval results and the first fix: source-diversity guard in `write_report`
**Baseline** (Sonnet 5.5, `evals/results/20261204-122819.json`): **8/13**. One failure (Acme) was
again a grader bug ("I found no evidence" didn't match the pattern) -> fixed, re-graded: **9/13**.
The 4 real failures all came from **under-researching**: reports built on 1-2 websites, and the
vector-DB comparison made **zero searches**, fetching vendor URLs from memory, so no independent
source was possible. The prompt already said "use at least 3 independent sources when the
question allows" - the model treated it as optional.

**Decision:**
- `write_report` now **rejects** a report citing fewer than `MIN_DOMAINS` (default 3, `.env`)
  different websites, telling Claude to read other independent sites and resubmit. Exempt:
  reports that say "insufficient evidence", and runs whose page budget is used up (so the guard
  can never loop forever; `MAX_STEPS` is a second backstop).
- Prompt: "Always start with web_search, never fetch URLs from memory"; comparisons must include
  a non-vendor source.

**Why code, not just prompt:** same reasoning as citation validation - a prompt asks, code
enforces. The traces proved it: in the "after" run **every one of the 11 sourced cases was
rejected once** by the guard before passing, i.e. the stronger prompt alone still produced
1-2-site reports.

**After** (`evals/results/20261204-125419.json`): **13/13, 91/91 checks.**

| | Before | After |
|---|---|---|
| Cases passed | 9/13 | 13/13 |
| Total cost (13 cases) | $0.48 | $1.20 (~$0.09/question) |
| Agent time | 364 s | 466 s |
| Typical steps (sourced cases) | 2-3 | 5-8 |

**Known limits (week 2):**
- **Cost x2.5**: every run pays one extra rejected round trip (the whole conversation is resent).
  Try making the model get it right first time, or check diversity earlier.
- **Subdomain loophole**: domains are compared by hostname, so `python.org`, `docs.python.org` and
  `devguide.python.org` count as 3 sites. Should group by organisation (registrable domain).
- **Counts sites, not quality**: small blogs satisfy the guard as well as official sources do.
  Needs an LLM-as-judge for source quality.
- **One run per case**: the agent is non-deterministic; 13/13 once is not 13/13 always. Run each
  case several times and report pass rates.

## 2026-12-04 - Week 1 reflection: what LangGraph made easy, and what got in the way
**Made easy**
- **The loop is a picture, not hidden control flow.** Nodes + conditional edges made every guard
  (step limit, nudge limit, refusal, "report saved -> stop") a small named routing function,
  easy to read, test and explain. In the raw loop they were `if`s scattered through a `while`.
- **State is explicit.** Pages fetched, step count and report path live in one typed state
  object instead of loop variables - and that is what week 2 checkpointing/resume builds on.
- **Reuse.** `bind_tools` accepted our existing Anthropic tool schemas and our own tools node
  reuses `run_tool`, so tools, tracer, prompt and evals are identical across raw loop and
  LangGraph - framework comparisons were fair and the switch cost little.

**Got in the way**
- **More concepts for the same loop**: state reducers (`add_messages`), runtime context vs
  state, `recursion_limit` (counts graph node runs, not model calls - easy to confuse with our
  `MAX_STEPS`).
- **Layering over the API**: Anthropic-specific options (effort, fallback beta) go through
  `ChatAnthropic` and `model_kwargs`; usage and stop reason are reshaped into LangChain's
  `usage_metadata` / `response_metadata`, so we had to learn both shapes.
- **Prebuilt pieces didn't fit**: the prebuilt `ToolNode` couldn't update our state (pages
  fetched, report path) or trace in order, so we wrote our own tools node anyway.
- **Not the framework's job**: the biggest quality win this week (the source-diversity guard)
  and the biggest flakiness (DuckDuckGo) were both in *our* tools. The framework controls the
  loop; evals and tool design decided the quality.

**Would I choose it again?** Yes for this project - control and visibility over the loop were
the deciding factors, and week 2 (checkpointing, human-in-the-loop, multi-step plans) plays to
LangGraph's strengths. For a simple single-agent tool loop, PydanticAI or the Anthropic Tool
Runner would have been less code.
