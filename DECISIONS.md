# Decisions

Dated log of choices and the reasons for them. Newest decisions are at the bottom of each day.

## 2026-12-04

### D1. Problem: ITC recovery from GSTR-2B mismatches
- **Options considered:**
  - "ask your books" chatbot
  - job-cost variance detective
  - construction pay-application reviewer
  - ITC recovery
- **Chosen:** ITC recovery. It is a real, recurring pain: every GST-registered business, every
  month. Money is directly at stake: under-claiming loses cash, and over-claiming brings notices and
  interest.
- **Why it suits an agent:** it needs judgement that a rule can't encode, and the ground truth can
  be built by construction, so evals can be exact rather than "looks right".
- **Rejected:** the chatbot was too close to "a single LLM call over a database". The pay-app
  reviewer needed construction documents we can't fake convincingly.

### D2. Model access: SubAPI, behind a plain OpenAI-compatible interface
- **Chosen:** SubAPI (local gateway on the Claude subscription), so no paid API key is needed and
  the bootcamp rule on paid keys is respected.
- **Portability:** the code only talks Chat Completions (`LLM_BASE_URL`, `LLM_API_KEY`,
  `AGENT_MODEL` in `.env`), so OpenAI, Gemini's OpenAI endpoint or Ollama work without code changes.
- **Constraints this imposes:**
  - no Responses API
  - tool calling is emulated, and SubAPI doesn't validate argument schemas, so we validate every
    argument ourselves
  - each call takes 3–9 s and resends the whole history
- **Default model:** `claude` (Sonnet, low effort). `claude/haiku` and `claude/opus` are one flag
  away.

### D3. "The model decides, code calculates"
- **In code:** all arithmetic (ITC amounts, totals, the claim / at-risk / next-period split) and
  exact matching.
- **For the model:** only the judgement: which category an open row belongs to, which row it pairs
  with, and whom to chase.
- **Why:** LLMs make arithmetic slips, and a wrong rupee figure in a GST return is the worst
  failure. It also makes evals sharper, because if the categories are right, the money is right.
- **Invariant:** `books_itc = claim_now + at_risk + claim_next_period + not_claimable + undecided`
  always holds.

### D4. Synthetic data with ground truth by construction
- **Generator:** `synth.py` builds each case from scenarios (clean match, format typo, GSTIN typo,
  value mismatch, late filer, non-filer, duplicate, missing in books, and next-month noise). It
  writes `answer.json` alongside, so ground truth comes with the data rather than being labelled
  later.
- **Realistic shapes:**
  - a Tally-like CSV register
  - GSTR-2B in a trimmed copy of the portal's JSON shape (`docdata.b2b[].inv[].items[]`, `dd-mm-yyyy`
    dates)
  - real GSTIN structure with a valid mod-36 checksum, so a mistyped GSTIN fails its checksum
  - intra-state CGST+SGST vs inter-state IGST
- **Rates:** the data uses only 5% and 18%, the slabs after the September 2025 rationalisation
  ("GST 2.0"). It avoids 12%/28%, which would be anachronistic for an October 2026 return. The
  demo's "rate differs" example therefore became a taxable-value mismatch that keeps the same
  rupee figures.
- **Traps:** cases where the obvious fuzzy match is wrong, because a fuzzy matcher with a threshold
  would be a non-agent solution:
  - adjacent serial numbers
  - the same number from a different supplier
  - November invoices in next month's 2B
  - a duplicate typed in a different format
- **No real data:** all names and GSTINs are invented, and emails use `.example`.

### D5. Raw loop first (`engines/raw_loop.py`): what was tedious to hand-roll
- **Message bookkeeping:** the assistant message must be rebuilt by hand, because the gateway
  rejects unknown fields. Each tool result must be paired with its `tool_call_id`, and the whole
  history resent every call.
- **Tool schemas:** these had to be hand-wired from pydantic, including JSON-parse failures of
  arguments and validation errors returned to the model in usable words.
- **Control flow:** guards like "finished but rows still open" or "step cap hit" become nested
  `if`s inside the loop. Every new guard makes the loop harder to read.
- **Retries and timeouts:** these are on the SDK client. Nothing retries a bad tool call by itself.
- **Streaming:** not needed, because the gateway buffers tool calls anyway.

### D6. Framework: LangGraph
- **Needs, from the problem:**
  1. works over plain Chat Completions with emulated tool calls (no Responses API)
  2. explicit, inspectable control flow, so guard steps (nudge, stop) sit in visible places
  3. easy per-step tracing of model and tool calls
  4. open source, Python
  5. headroom for Week 2: retries per node, checkpoints and persistence, human approval before
     sending emails
- **Shortlist:**
  - **LangGraph:** explicit `StateGraph`, prebuilt `ToolNode` with error handling, conditional
    edges for guards, checkpointers and `interrupt` for human-in-the-loop later. Uses
    `langchain-openai` `ChatOpenAI`, which talks to any OpenAI-compatible URL.
  - **OpenAI Agents SDK:** clean agent/handoff model and built-in tracing. But it defaults to the
    Responses API (which SubAPI doesn't serve; Chat Completions needs extra config), and its built-in
    tracing exports to OpenAI's platform by default.
  - **PydanticAI:** excellent typed tools and output validation. Its control flow is more implicit
    (agent run loop), so placing custom guard steps between model and tools is less natural than
    graph nodes.
- **Spike:**
  - LangGraph: built in full. The same tools, prompt and tracer worked unchanged; the graph file is
    about 150 lines.
  - The other two: judged from their documentation only, given the one-day build. Week 2 can spike
    PydanticAI properly if LangGraph gets in the way.
- **Chosen:** LangGraph, as an explicit graph rather than the prebuilt `create_react_agent`, so the
  guard nodes are visible in the code and the README diagram.

### D7. Tool design: batch everything, about 6 model calls per month
- **Why:** each SubAPI call costs 3–9 s and resends the whole history, so per-row tool calls (3
  tools × 20 rows) would mean 60 calls and minutes per client.
- **Batching:** `find_candidates` takes all open ids at once, and `record_decisions` takes a list.
- **Result:** a month needs about 6 model calls whatever its size (exact matching in code keeps the
  open set small).
- **Evidence over verdicts:** tools return evidence (similarity, same serial, already linked, GSTIN
  checksum), never a verdict, so the judgement stays with the model and is visible in each
  decision's `note`.

### D8. Week 1 guardrails (kept small on purpose)
- step cap
- pydantic validation of every argument
- domain rules in `record_decisions`:
  - a 2B row can't be paired twice
  - links must point at the right kind of row
  - rows cleared by code can't be overridden
- rejections are returned as sentences that suggest the fix, e.g. "already paired with B05 … it is
  a DUPLICATE_IN_BOOKS of it"
- emails are drafts only, and only for categories that cost ITC
- one nudge if the model tries to finish with open rows

Week 2 hardens this further.

### D9. Tracing: own JSONL rather than LangSmith or another hosted tracer
- **Why:** no external account, nothing leaves the machine (GST data is sensitive in real life), it
  works offline, and it is identical across the three engines, so their runs are directly
  comparable.
- **Contents:** each `llm_call` and `tool_call` line carries latency and tokens; `run_end` carries
  totals.

### D10. Eval design: all-or-nothing per case, plus a no-model baseline
- **Pass rule:** a case passes only if rows, totals, emails and completion are all right. Row
  accuracy is reported alongside, to show partial credit.
- **Baseline:** the `rules` engine (exact match only, everything else `NOT_FILED`) is the "Excel
  VLOOKUP" baseline. It must score clearly lower than the agent, or the evals aren't measuring
  judgement.
- **Baseline result (2026-12-04):** 3/13 cases, 76% row accuracy. It passes only the clean month,
  the missing-bills case and the different-supplier trap, where "don't pair anything" happens to be
  right.

### D11. Fixing the failures the eval found (Haiku run)

**What failed.** Sonnet passed 13/13 on the first run. Haiku passed 10/13. The traces showed why:

- **case_04 and case_12:** the model replied that "reconcile_exact isn't available in this
  session" without calling it. This is a small model on emulated tool calls.
  - In case_04, after the nudge it skipped exact matching, sent all 20 rows to `find_candidates`,
    and labelled 8 exact matches `TYPO_MATCH`.
  - In case_12 it ran exact matching, then claimed `find_candidates` was unavailable and gave up
    with 4 rows open. Only one nudge was allowed.
- **case_02:** every row was decided correctly, but the email to the non-filer was never drafted.

**Fixes.** All of them are in the harness; tool logic and prompt rules are unchanged:

1. A **`prepare` node** runs `reconcile_exact` in code before the first model call. A
   deterministic step shouldn't cost a model call. Showing the model a completed tool call also
   shows it the tools are real.
2. `find_candidates`, `record_decisions` and `compute_itc_summary` **refuse to run before the exact
   pass**. The refusal says what to do.
3. The **finish guard checks pending work**: open rows *and* suppliers costing ITC with no draft.
   It can nudge up to 2 times, naming the exact calls still needed.

**Result:**

| Model | Before | After |
|---|---|---|
| Haiku | 10/13 | 13/13 |
| Sonnet | 13/13, 5.6 model calls and 25.0 s per case | 13/13, 4.5 model calls and 22.3 s per case |

No nudge fired in the re-runs, so the `prepare` node was the fix that mattered. The guards stay as
a safety net. These are single runs; run-to-run variance is not measured yet (Week 3 plan: 3 runs
per case).

### D12. Ablation switch: `--disable-tool`
- **Why:** if a weakened agent scores the same as the real one, the evals measure nothing.
  `itc eval --disable-tool <name>` hides a tool from the agent, to check that the scores drop.
- **Evidence so far that the evals discriminate:**
  - the rules baseline scores 3/13
  - Haiku before the D11 fixes scored 10/13
  - with `find_candidates` disabled, Sonnet drops to **5/13** (86% row accuracy). Without
    evidence the agent leaves the hard rows undecided instead of guessing, and the "finished"
    check fails them. That is the behaviour we want from it, and the evals register it.

### D13. A local web UI, kept as a thin layer
- **Why:** the terminal trace is right for engineers. Accountants and a show-and-tell audience need
  to *see* the month: what was claimed, what is at risk, why each bill got its label, and what the
  email says.
- **Shape:**
  - **FastAPI** exposes the cases, starts runs and streams trace events to the browser with
    Server-Sent Events.
  - **React (Vite + TypeScript)** renders them.
  - The UI calls the same `run_case()` as the CLI, through a small optional `on_event` hook in the
    tracer, so the agent, tools and evals are untouched and UI runs leave the same trace, result
    and report files.
  - One run at a time, because SubAPI serves 2 requests at once.
- **Kept out:** no auth, no database, no editing of decisions. Approving or overriding a decision
  in the UI is a Week 2 human-in-the-loop item (LangGraph `interrupt`).
- **Bug found while testing it:** the page went blank on the first run. Newer Chrome returns a
  Promise from `scrollIntoView`, and an arrow-function `useEffect` passed that Promise back to
  React as its "cleanup". Fixed by using a block body.

<!-- REFLECTION:START -->
### Reflection (Week 1): what LangGraph made easy, and what got in the way

**Made easy**

- **Guards are nodes.** `prepare`, `nudge` and `stop` are ~10-line nodes wired with conditional
  edges. In the raw loop each one is another branch inside a `while` loop. Adding `prepare` after
  the Haiku failures took about 15 lines and no change to any tool.
- **`ToolNode`** ran parallel tool calls (two email drafts in one step) and turned tool exceptions
  into messages the model can read.
- **Tool schemas.** `bind_tools` turned the pydantic argument models into tool JSON that is more
  compact than my hand-written version. The raw loop used about 12% more tokens per case
  (48.6k vs 43.5k, first comparable run).
- **The README diagram** came free from `get_graph().draw_mermaid()`.

**Got in the way**

- **Tracing.** LangChain callbacks would have been a second tracing system, so I trace inside my
  own nodes instead. `ToolNode` catches argument-validation errors before my tool function runs, so
  I had to scan `ToolMessage`s with `status="error"` to keep those in the trace.
- **Argument objects.** `StructuredTool` hands the function validated pydantic objects, not the raw
  dict the model sent, so tracing needed an extra normalisation step.
- **Hidden wire format.** The layers (ChatOpenAI → LangChain messages → OpenAI format) hide the
  exact request. SubAPI's "unknown field" rejections were much easier to understand in the raw
  loop.
- **Weight.** The LangChain/LangGraph stack brings most of the project's ~50 installed packages,
  against a handful for the raw loop, plus about a second of import and compile before the first
  call.
- **No protection from the real failure.** The framework didn't prevent the Haiku failure. A
  prebuilt ReAct agent would have failed the same way. The fix was a design change, which the
  explicit graph made cheap.

**Net.** For a short loop with six tools, the framework's value this week was the explicit graph
plus `ToolNode`. It should pay off more in Week 2:

- checkpointing
- `interrupt` for human approval before an email is sent
- per-node retries and timeouts
- loop detection as a node
<!-- REFLECTION:END -->
