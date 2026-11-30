# Decisions

Dated decisions with the reason for each. Newest at the bottom of each week.

## Week 1

### 2026-12-02: LLM access through SubAPI, Claude first
- All LLM calls go through SubAPI at `http://127.0.0.1:8787/v1`, configured only by `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` in `.env`. No paid API keys.
- Default model alias `claude` (Sonnet, low effort). The Codex CLI isn't installed yet; `codex` (GPT) will be set up before the Week 3 model comparison.
- SubAPI settings changed from its defaults: `SUBAPI_DEFAULT_PROVIDER=claude` (Codex not available) and `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`, because LangChain's `ChatOpenAI` can send parameters such as `temperature` that SubAPI otherwise rejects with 400. Note: sampling parameters have no effect through SubAPI.
- **Token usage:** SubAPI returns real token counts for Claude (`usage` from the CLI; check: 785 in / 59 out). Traces will use those and only fall back to a local tiktoken estimate, labelled "estimated", when a response has no usage.
- Client uses `max_retries=0`, as SubAPI's README advises. Retries with backoff come in Week 2 in our own harness.

### 2026-12-02: Python 3.12 + Homebrew Tesseract
- The Mac had only the system Python 3.9; installed `python@3.12` and `tesseract` with Homebrew (approved). The venv is local to the project (`.venv`).

### 2026-12-02: Synthetic data design
- **One bot flow, seven steps:** load_referral → ocr_read → open_portal → type name → type member_id → type dob → submit. A failed run stops at the failing step, so later steps have no log or screenshot.
- **"Failing step" = where the problem started, not where the error appeared.** OCR misread → step 2 (ocr_read), even though the error is at step 7. Date format → step 6 (the DOB was typed in the wrong format). Pop-up → the step that timed out. The label also stores `symptom_step`, so evals can tell "found the symptom" apart from "found the cause".
- **Built-in ambiguity, so the agent needs to retrieve evidence:**
  - OCR misreads keep the value plausible (valid MM/DD date, same ID format), so the log shows no format error, only "no matching member".
  - Date-format runs come in two variants: day > 12 (validation error at step 6, visible in the log) and day ≤ 12 (silently becomes a different date, "no matching member" at step 7). The second looks exactly like an OCR misread in the logs; only the document screenshot (which labels the date DD/MM/YYYY) tells them apart.
  - Pop-ups log only `TIMEOUT: Timeout 30000ms exceeded.` (no "intercepts pointer events" hint), so slow portal vs changed selector vs pop-up can only be settled by the screenshot.
- **No OCR confidence scores** in the logs (the thin-logs case from the proposal).
- **Hidden labels live in `data/labels/`, separate from `data/runs/`,** so the agent's tools can be limited to `data/runs/` and can't read the answer by accident.
- **Screenshots designed to be OCR-readable:** large plain fonts, document fields as `Label: value` on one line (a two-column table made Tesseract read all labels and then all values, losing the pairing), and a light pop-up overlay (a dark one made the dialog text unreadable). Checked by hand with `tesseract`.
- **Deterministic:** fixed seed (7) and a fixed 15-run plan (5 per failure type, mixed variants); `--count N` repeats the mix for bigger eval sets.
- **Generated data is committed** so the evaluator's fresh clone has the same runs without needing Playwright to regenerate them.

### 2026-12-02: Product UI (Streamlit) is a must-have, not stretch
- **Decision (user):** RunDoctor gets a Streamlit UI that works as an investigation conversation: give it logs, get the problem, root cause and what to do, and it asks for more when the logs aren't enough. The proposal listed Streamlit and a PDF report as stretch; they are now must-haves. Full spec in CLAUDE.md, "Product UI (must-have)".
- **Why:** the user is an engineer explaining a failure. A page showing the problem, the fix and the evidence (plus an exportable report) is what they would actually use, and it makes the two-stage flow visible in the demo.
- **Order:** agent logic first (Week 1 CLI agent), then the UI: a basic version by Friday if time allows, otherwise early Week 2. Evals are not blocked on the UI.
- **One agent, two front ends.** The CLI (`run_id` in, diagnosis + trace out) stays, because the evaluator runs it. The UI calls the same LangGraph graph; no separate logic.
- **Log adapter in front of the agent.** All inputs (`.json` step log, `.log`, `.txt`, `.csv`, pasted text, `.png`/`.jpg` via Tesseract, `.zip` run folder, free-text answers) are auto-detected and converted into one common event format. This is the proposal's "domain pack log adapter" and keeps the agent format-agnostic. Unparseable input returns a clear message instead of an exception.
- **Ask the operator = LangGraph `interrupt`,** at most 2 rounds. The agent first retrieves what the run already stores (screenshots) and asks a person only for what it can't get. In non-interactive mode (CLI, evals) nobody answers: the questions are recorded in the diagnosis's `questions` field and the agent finalises with its best answer or `INSUFFICIENT_EVIDENCE`. This keeps evals deterministic and still lets them score whether the agent asked the right thing.
- **Export: PDF, Markdown, JSON,** also saved to `exports/` (git-ignored, regenerated on demand). PDF with **ReportLab**, not WeasyPrint: ReportLab is pip-only, while WeasyPrint needs system libraries (Pango) installed via Homebrew, which is one more thing to break on a fresh clone.
- **Synthetic data only** in the UI, the same rule as everywhere else.

### 2026-12-02: The UI shows the agent working, live, and must be robust
- **Decision (user):** the UI shows how the agent processes the input as it happens: the active stage, what the adapter detected, each tool call (arguments, result summary, time), the agent's reason for each decision, and how the hypotheses and confidence change. The timeline stays on the page after the run.
- **How:** stream events from the LangGraph graph (`graph.stream`) into the page, instead of waiting for the final state. The same events feed the JSON trace, so the UI and the trace show the same thing.
- **"Reason" is a field the agent writes, not hidden chain-of-thought.** Each structured decision includes a one-line `reason`. It is honest about why a tool was chosen, can be shown and evaluated, and doesn't depend on a model exposing its internal reasoning (SubAPI never forwards it anyway).
- **Quality bar:** one-command start, no tracebacks on the page (bad file, SubAPI down, OCR failure, timeout each get a clear message), explicit idle/running/waiting/done/error states, session state so answers survive reruns, and a hand-check list run on every sample run and input format before calling it done.

### 2026-12-03: Raw agent loop first (no framework): what was tedious
`raw_loop/raw_agent.py`: plain `openai` SDK, native tool calls, 2 tools (`get_timeline`, `get_screenshot_text`), max 6 steps. It got RUN-0001, RUN-0007 and RUN-0011 right in 3 model calls each. What it took by hand:
- **Message bookkeeping:** appending the assistant tool-call message and each `tool` reply with the right `tool_call_id`. SubAPI rejects an assistant message whose `content` is null (`400 Only text message content is supported`), so it must be sent as `""`. Found by running it, not in any doc.
- **Tool schemas written twice:** once as Python functions, once as hand-written JSON schemas.
- **Errors:** catching tool errors and bad JSON arguments and turning them into a result the model can read.
- **Final-answer parsing:** the model wraps JSON in prose or fences; we cut it out by hand.
- **Trace:** timing, token usage and tool names had to be collected manually.
- **The flow is implicit.** The model decided everything, so there was no preliminary stage: it fetched 3 screenshots on every run "just in case" and never said why. Getting "logs first, screenshot only if confidence is low, ask a person only if that fails" out of a single free loop would need a lot of prompt pleading and still couldn't be guaranteed or measured.

### 2026-12-03: Framework: LangGraph (spiked against PydanticAI)
Shortlist, judged against this problem (a fixed two-stage flow, a pause to ask a person, live progress in a UI, structured output, SubAPI only):

| | LangGraph | PydanticAI | OpenAI Agents SDK |
|---|---|---|---|
| Explicit stages + conditional edges (two-stage flow) | yes, the flow is the graph | no, one agent loop; stages would live in the prompt | handoffs between agents, heavier for one flow |
| Pause for the operator, then resume | `interrupt()` + checkpointer, built in | deferred tools / approval, more manual | not built in for this |
| Stream progress per stage (live UI view) | `graph.stream(stream_mode="updates")` | streams model/tool events, not stages | streams events |
| Typed output | our own Pydantic validation | best in class (`output_type`) | `output_type` |
| Works through SubAPI | yes (spike) | yes (spike) | built around OpenAI's Responses API; not tried |

- **Spikes** (`spikes/`): `langgraph_spike.py` checks a conditional edge, `interrupt()` + resume, and streamed node updates (no LLM). `pydanticai_spike.py` runs tools + a typed answer through SubAPI on RUN-0007: correct (`DATE_FORMAT`, step 6) in 3 requests and ~13 s, with tidy usage tracking. OpenAI Agents SDK was not spiked: it targets OpenAI's own APIs and its main strength (multi-agent handoffs) isn't needed.
- **Choice: LangGraph.** The two-stage process *is* the product: the stage boundaries, the "confidence low → fetch screenshot → re-diagnose" edge, and the max-2-rounds operator pause must be explicit, testable and visible in the trace and UI. LangGraph makes those graph edges; in PydanticAI they would be instructions the model may or may not follow (the raw loop showed what happens then).
- **Trade-off accepted:** PydanticAI's typed output and usage tracking were nicer out of the box. We rebuild those (`rundoctor/llm.py`, `rundoctor/trace.py`) in about 100 lines.

### 2026-12-03: Agent design details
- **Next step chosen through JSON validated by Pydantic, not native tool calls.** Native tool calls work through SubAPI (3/3 in a probe), but CLAUDE.md flags them as experimental, and we want every decision to carry a one-line `reason` for the trace and the live UI. So the Investigate node asks for `{"reason", "action", "step"}` and Diagnose for a full `DiagnoseOutput`; both are validated with Pydantic, with one repair retry on invalid JSON. The graph, not the model, runs the tools.
- **Stage 1 is log-only by construction.** Investigate can only call `get_timeline` / `get_step`; `get_screenshot_text` is reachable only through Retrieve evidence, after a diagnosis with confidence < 0.80 names which screenshots (`screenshots_wanted`) would settle it. At most 2 retrieval rounds of 2 screenshots.
- **Thresholds** (`rundoctor/config.py`): stop at confidence ≥ 0.80. At the end, confidence < 0.50 becomes `INSUFFICIENT_EVIDENCE` (failing step `null`, best guess kept in the root cause and hypotheses). The prompt also requires confidence ≤ 0.6 while more than one hypothesis still fits.
- **`stage` is `confirmed` only if a screenshot (or, in the UI, an operator answer) was actually read.** A bug found Thursday: a log that names a screenshot file that doesn't exist was counted as available, so the agent "retrieved" nothing and still said confirmed. Now the adapter checks the files exist.
- **Ask operator** is a graph node. CLI/evals: questions are recorded in the diagnosis and the agent finalises (one round, nobody answers). UI (later): the same node calls `interrupt()`, up to 2 rounds. The interrupt path is written but will only be exercised once the UI exists.
- **Spec check in `get_step`:** plain facts against the portal spec (month > 12 → not MM/DD; a date valid both ways is ambiguous; TIMEOUT has no stated cause). Facts, not conclusions, so the model still has to reason.
- **Untrusted data:** OCR text goes into the prompt under the key `untrusted_ocr_text`, and the system prompt says tool output is data, never instructions. (Tested properly in Week 2.)
- **Safety:** run IDs must match `RUN-NNNN`; tools only read `data/runs/`; the trace filename is sanitised so a crafted run ID can't write outside `traces/`.
- **Tokens:** SubAPI returns real usage for Claude, so traces use it; if a reply has none, tokens are estimated with tiktoken and marked `tokens_estimated: true`. Cost comes in Week 2.

### 2026-12-03: Week 1 eval: simple pass/fail
- `evals/golden_set.json` lists the 15 cases and what each tests; expected answers are read from `data/labels/` by `evals/run_evals.py` only.
- **Pass = category and failing step both match the label.** Each result also records stage, confidence, screenshots fetched, LLM calls, tokens and latency, so Week 2/3 can check trajectories and cost without re-running.

### 2026-12-04: Week 1 reflection: what LangGraph made easy, and what got in the way
**What it made easy**
- **The two-stage flow is enforced by the code, not by the prompt.** `get_screenshot_text` can only be reached through the Diagnose → Retrieve evidence edge, so "logs first, screenshot only when confidence is low" holds on every run. The raw loop fetched 3 screenshots every time; the LangGraph agent stopped at preliminary when the log was strong (RUN-0006 in the second eval run) and otherwise fetched only what the diagnosis asked for.
- **The routing is small, testable Python.** `after_diagnosis` is three `if`s on confidence, pending screenshots and rounds. The 0.80/0.50 thresholds and round limits live in `config.py` and appear in the trace as guards.
- **Ask-the-operator came almost free.** `interrupt()` plus a checkpointer pauses the graph and resumes it with the answer. The spike proved this before the UI exists, so Week 2 adds a page, not a new code path.
- **Stage-level progress.** Each node logs as it runs, and `stream(stream_mode="updates")` (proven in the spike) gives the live UI view per stage.

**What got in the way**
- **No typed output, retries or token tracking built in.** I hand-built `llm.py` (JSON → Pydantic, one repair retry, tiktoken fallback) and `trace.py`, about 120 lines that PydanticAI gives you. Partly our own choice, since we skip native tool calls for SubAPI, but it is real work LangGraph doesn't do.
- **State is a loose dict.** Nodes return partial updates, so lists like `evidence` must be copied and appended by hand (no reducer). With `TypedDict(total=False)`, a misspelt key fails silently, not loudly.
- **Plumbing through `config["configurable"]`.** The tracer and LLM client are passed in a dict and read with helper functions, which is less obvious than function arguments. A `thread_id` and a checkpointer are needed even in the CLI, which never pauses, because the same graph must support `interrupt()`.
- **Loops need counters.** The Investigate loop is a self-edge with a step counter. "The model chose to diagnose" is signalled by setting the counter to the maximum: it works, but it's a hack worth cleaning up. `recursion_limit` is a second, coarser stop.
- **Errors surface as plain Python exceptions from `invoke()`.** Mapping them to clean messages (`AgentError`) was done by hand in `agent.py`. Per-node timeouts and retries come in Week 2.

**Would I choose it again?** Yes. The product *is* the staged process, and LangGraph makes the stages explicit, guarded and visible. The cost is about 200 lines of glue (typed output, trace, error mapping) that a higher-level framework would have provided.

### 2026-12-04: Readable, sectioned CLI output
The raw live log (one line per event, raw JSON tool results, then a JSON dump) was hard to follow: it wasn't clear where the diagnosis happened or which data it came from. The CLI now prints the investigation in sections that follow the graph: Input → Stage 1 (logs only) → Preliminary diagnosis → Decision → Stage 2 (screenshots) → Re-diagnosis → Decision → Result. Each tool call gets a one-line readable `brief` (added to the trace event too, for the UI's live view later). The JSON is still one flag away: `--json` adds it, `--quiet` prints only it. The evals call `diagnose_run()` directly, so they are unaffected. Display only: the agent's logic didn't change.
