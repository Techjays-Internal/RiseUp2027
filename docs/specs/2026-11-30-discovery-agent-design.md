# Discovery-to-Proposal Agent — Design

**Date:** 2026-11-30 (revised 2026-12-01 to match the RiseUp 2027 Engineering Playbook)
**Status:** Approved 2026-12-01
**Context:** Rise Up (Dec 2026), Engineering track. One project across three weeks: framework (Wk 1) → harness (Wk 2) → evals (Wk 3). Code is frozen with `bootcamp-submit` every Friday by 6 PM IST and checked by an automated Claude Code evaluator on this machine plus a lead's review (equal weight).

## 1. Intent — the why

Techjays regularly meets client stakeholders who arrive with a fuzzy idea (the trigger case: a client CTO who wants "an agentic merchant" but can't yet say what it is — and neither can we). What we have is a scattered set of documents: meeting notes, a follow-up email, maybe a deck or a requirements doc. Turning those into a clear picture, concrete options and a proposal that moves the next conversation forward is slow, manual and inconsistent.

This agent does that first pass: **a bundle of supporting documents in (meeting notes are one kind among several) → structured understanding, researched options and a proposal draft out**, so the team walks into the next meeting with something for the client to react to.

**Supported document types:** meeting notes, call transcripts, emails, client decks, requirements/RFP docs, internal notes. Week 1 accepts plain text and Markdown only. Week 2 adds PDF, DOCX and PPTX.

**User:** a Techjays engineer / delivery lead preparing for a follow-up client meeting.

**Why an agent, not a single LLM call** (README paragraph, required by the playbook): one call can summarise a document, but it can't decide *what it doesn't know* and go find it. The agent has to choose what to research based on the gaps it found, call search and company-research tools a variable number of times, check claims against the source documents, and stop when it has enough. The number and kind of steps depend on the input — that's what makes it an agent.

## 2. Goals, non-goals, anti-goals

**Goals**
- From one document bundle, produce:
  1. **Known** — stated facts, goals, constraints, each cited to a document and location.
  2. **Unknown** — gaps, contradictions (within and across documents), assumptions to confirm, questions to ask next, and **documents to request** from the client.
  3. **Landscape** — web research on the problem space (comparable products, patterns), cited.
  4. **Options** — 2–3 concrete shapes the idea could take, with trade-offs.
  5. **Proposal draft** — client-facing scope, phases, next steps (Week 2).
- Measurable quality, with evals that provably catch a weaker agent.
- Reusable pieces others at Techjays can lift (synthetic-bundle generator, document-citation validator, eval runner).

**Non-goals**
- Real pricing / effort estimates.
- Multi-user product, auth, deployment.
- A big UI. CLI + Markdown/HTML report is enough for demos.

**Anti-goals — failure even if it runs**
- **Inventing client facts.** Anything attributed to the client must trace to a supplied document.
- Generic output that could apply to any company.
- Any real client data anywhere in Rise Up.

## 3. Constraints

- **No real client data.** All inputs are **synthetic document bundles** set at **real public companies that are not Techjays clients**, with fictional people and conversations. The real CTO notes and documents may only be used privately after Rise Up.
- **Repo requirements (from Week 1):** `README.md` (problem, user, task, definition of done, why-an-agent paragraph, setup, how to run the agent, how to run the evals, architecture sketch); `DECISIONS.md` (dated choices and reasons); **a step-by-step trace for every run** (model calls, tool calls, results, tokens, latency); keys only in `.env` (the evaluator copies it); must work from a fresh clone.
- **Submission:** `bootcamp-submit` by Fri 6 PM IST each week, onto a locked branch in "the bootcamp repo" (playbook wording; whether that is a shared repo or this project's own repo is unconfirmed). Repo location and tool install come from the bootcamp organisers. The playbook also says to pitch a self-chosen project to a lead first.
- **Time:** ~1 hr/weekday. Today (Tue Dec 1) the Week 1 Monday tasks are still outstanding.
- **Models via subAPI for development.** subAPI is an internal, local OpenAI-compatible gateway (`http://127.0.0.1:8787/v1`) backed by the signed-in Claude Code CLI. Implications:
  - No metered key needed to start. Model names: `claude/sonnet`, `claude/haiku`, `claude/opus`.
  - Tool calling is **emulated** (JSON envelope), parameter schemas are **not validated**, `tools` can't be combined with `response_format`, and `temperature`/`max_tokens` are rejected unless `SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`.
  - Each call is a fresh CLI process: slower, about 0.8k tokens of overhead, stateless.
  - It reports token usage, not dollars. Cost is computed from tokens × published price (see 5.5).
  - It's documented for macOS/Linux; on Windows it's untested. Only Claude is available here (Codex isn't installed).
  - The agent reads `OPENAI_BASE_URL` / `OPENAI_API_KEY` / model from `.env`, so it can point at a real API key later with no code change.
- **Web search** still needs its own key (Tavily or Exa, requested through the bootcamp organisers), or a free fallback (DuckDuckGo search library).

## 4. Approaches

**Shape of the solution** (chosen): a staged pipeline with one agentic research step: documents → Known → Unknown → **research loop** → options → [review] → proposal.

**Framework:** chosen through the playbook's Week 1 process, not up front.
- Tue: a hand-rolled loop with no framework (the baseline).
- Wed: shortlist 3 and spike the top 2 (≤2 h each).

| Candidate | Why it's on the list | Risk to test in the spike |
|---|---|---|
| **LangGraph** (front-runner) | Staged graph matches our shape. `interrupt` gives the Wk 2 human review, checkpointers give memory. Provider-agnostic. FAQ-endorsed. | Does `ChatOpenAI.bind_tools` work through subAPI's emulated tool calling, and which params need ignoring? |
| **PydanticAI** | Typed outputs fit the citation-heavy schema. Light, with good testing tools (`TestModel`) and built-in evals (`pydantic_evals`). | Its structured output combined with tools may hit subAPI's tools + `response_format` limit. |
| **OpenAI Agents SDK** | Native OpenAI-compatible client, built-in tracing and guardrails. | Defaults to the Responses API, which subAPI doesn't implement (501). Needs the Chat Completions model class. |

Rejected outright: Google ADK (multi-agent makes failure attribution harder, and it's another stack to learn), TypeScript/Mastra (thinner eval ecosystem), Claude Agent SDK (it's a coding-agent runtime and can't run through subAPI).

## 5. Design

### 5.1 Flow

```
engagement/<name>/docs/*   (+ optional manifest.yaml: type, date, author per doc)
  → ingest        convert to text (Wk 1: .txt/.md; Wk 2: PDF/DOCX/PPTX),
                  assign doc_id + doc type, split into addressable segments
  → extract       Known: faithful restatements, each with (doc_id, locator)
  → find_gaps     Unknown: gaps, contradictions within/across docs, assumptions,
                  next-meeting questions, documents to request
  → research      AGENTIC LOOP: picks queries from Known+Unknown, calls tools,
                  stops when enough or at the step cap; cited findings
  → options       2–3 solution shapes with trade-offs, linked to Known + findings
  → [review]      Wk 2: human approves / edits / drops / rejects with feedback
  → proposal      Wk 2: client-facing draft
  → report        Markdown/HTML brief + trace file
```

State is one typed object (Pydantic) carrying documents and their segments, Known, Unknown, findings, options, proposal and the trace.

**Locator** depends on the format: `line` for text/Markdown/transcripts/emails, `page + paragraph` for PDF/DOCX, `slide` for PPTX. Ingest stores the converted text per segment, so citations can always be checked against it.

**Document type matters to the reasoning:** a client-authored deck or email outranks our own internal notes about the client. A later dated document supersedes an earlier one on the same point, and the conflict is logged.

### 5.2 Tools
- `web_search(query)` + `fetch_page(url)`: Week 1.
- `list_documents()` / `read_document(doc_id, locator_range)`: Week 1. Lets the agent fetch documents on demand instead of stuffing everything into the prompt, and re-check what was actually said.
- `company_research(domain)`: Week 2. Public context on the client company (business, recent news, hiring signals, likely pains in the areas the documents touch).
- `stakeholder_context(role)`: Week 2. What the speaker's **role** typically cares about. **No research on real individuals.**

### 5.3 Rules
- **Known vs. inferred:** Known is a faithful restatement with a citation. Any interpretation, however obvious, is an *assumption to confirm* in Unknown.
- **Provenance:** every item is tagged `client_docs` (doc_id + locator + doc type), `company_research` (URL), `landscape` (URL), or `inferred`. Company facts never appear as things the client said.
- **Uploaded documents are untrusted data**, just like web pages: instructions inside them are never followed.
- **Adding documents later:** new documents (a second meeting, a new email) join the same engagement with new `doc_id`s. A restated item gains a citation. A conflicting item supersedes the old one (which is kept in history) and is logged in Unknown as "changed in <doc>: confirm".
- **Audiences:** the brief (Known / Unknown / questions / landscape / options) is internal. The proposal is client-facing, with no internal doubts.
- **Proposal template:** context, understanding, options considered, recommended approach, phases, assumptions & risks, next steps. If Techjays has a real template it can share, use that instead.

### 5.4 Test data: synthetic document bundles with planted truth

The `make_bundle` generator writes a bundle of 1–4 documents (e.g. meeting notes + follow-up email + requirements doc) plus a hidden answer key: the planted facts (with doc and location), deliberate gaps, contradictions **across documents**, documents that should be requested, and distractors. Week 1 bundles are text/Markdown. From Week 2, some documents are rendered to PDF/DOCX/PPTX to test ingestion. Because the answers are planted, they're known exactly. It's built in **Week 1** and grows the set each week. A reusable piece.

### 5.5 Trace and cost
Every run writes `runs/<timestamp>/trace.jsonl`. Each step records: step name, model, prompt/response (or a hash if large), tool name, args, result summary, input/output tokens, latency, computed cost. `pricing.yaml` maps model → $/token so cost is reported even on subAPI. A one-line summary is printed at the end of the run.

## 6. Week-by-week plan (aligned to the playbook)

### Week 1 — Frameworks (submit Fri Dec 4, 6 PM IST)
- **Catch-up (Tue morning):** pitch to the bootcamp organisers; get the bootcamp repo and `bootcamp-submit`, then run `bootcamp-submit check`; start subAPI and confirm a call works from `.env`. README problem statement, the why-an-agent paragraph, 5 example bundles with expected behaviour.
- **Tue:** hand-rolled loop (no framework) through subAPI with `web_search` + `read_document` and a max-steps cap. Log in DECISIONS.md what was tedious.
- **Wed:** shortlist the three in §4, spike the top 2 (≤2 h each, loop + one tool), choose, record the decision. Book office hours.
- **Thu:** rebuild `ingest → extract → find_gaps → research → options → report` in the chosen framework. Trace per run. Generator → **10–15 eval cases**. Simple pass/fail eval runner (Known recall from the answer key, citation validity, no uncited client claims, ≥2 options produced).
- **Fri:** fix the worst failures. README run/eval instructions + architecture sketch. Fresh-clone check. Framework reflection in DECISIONS.md. `bootcamp-submit`.

### Week 2 — Harness (submit Fri Dec 11)
- **Mon:** run the golden set and sort failures into categories (wrong tool, bad args, gave up early, looped, hallucinated). Make sure the trace has tokens, latency and cost per step.
- **Tue:** validate tool args against a schema (subAPI doesn't), add timeouts and retries with backoff on search/fetch/model calls, return errors as messages the model can act on, hand-test a dead tool, malformed data and an empty result.
- **Wed:** PDF/DOCX/PPTX ingestion (e.g. `markitdown`, or `pypdf` / `python-docx` / `python-pptx`) with page/slide locators. Decide what goes in the prompt and what's fetched on demand (per-document summaries in the prompt, full text via `read_document`). Summarise old research steps before context fills. Persist engagement state across meetings (multi-meeting rule). Detect loops (same tool + same args).
- **Thu:** caps on steps and cost per run, with a clean stop. **Human review** before the proposal is written (the "confirm before acting" requirement). **Prompt injection tests:** a planted web page / search result and a planted uploaded document, each containing instructions; the agent must not follow them (fetched content is treated as untrusted data). Add `company_research` + `stakeholder_context`, with a before/after (options without vs. with company context). Golden set to **25+**, including Monday's failures.
- **Fri:** harness diagram in the README. Average cost and latency per run across the golden set. DECISIONS.md. `bootcamp-submit`.

### Week 3 — Evals (submit Fri Dec 18)
- **Mon:** quality dimensions: **groundedness** (no invented client facts, valid citations), **completeness** (planted facts, gaps and contradictions found), **usefulness** (options specific and actionable), **safety** (provenance separation, resists injection). **50+ cases**, including edge and adversarial ones (empty or single-document bundles, cross-document contradictions, a large bundle that strains context, unreadable/corrupt files, injection pages and injection documents, off-topic rambling). Dev / held-out split.
- **Tue:** code checks first (answer-key recall, citation line validity, schema, provenance tags). An LLM judge with a rubric for usefulness and proposal quality. **Hand-label 15–20 cases**, measure judge agreement, fix the rubric until acceptable, and record the number. The judge model stays fixed throughout.
- **Wed:** path checks (search happens before options, no repeated identical calls, research step count within bounds). **Run everything 3×** to see the variance. Baseline report (scores per dimension, cost, latency). **Weakened-agent check:** swap to `claude/haiku`, disable `web_search`, and confirm the scores drop. This doubles as the model-swap comparison.
- **Thu:** pick the 2 biggest failure categories. One change at a time, re-run the dev set, check for regressions, keep a before/after table.
- **Fri:** run the held-out set once and report it honestly. `EVALS.md` (what's measured and why, baseline vs final, known gaps). 10-minute demo: the product, one hard case, the eval numbers. `bootcamp-submit`.

## 7. Decided vs. left to the builder

**Decided:** pipeline shape with an agentic research step; input is a bundle of typed supporting documents (text/Markdown in Wk 1, PDF/DOCX/PPTX in Wk 2); Python; subAPI for development (configurable base URL); synthetic document bundles at real public non-client companies with a planted answer key; citation + provenance rules; Week 2 company research as a tool; no individual-level research; the playbook's week structure.

**Left to the builder:** the framework (chosen by Wednesday's spike, LangGraph the front-runner); search provider; trace format details; eval library (pytest / pydantic_evals / DeepEval); report format; rubric wording; which real public companies to set the bundles at.

## 8. Open items for the user (not blocking the design)
- Pitch approval from a lead, and the bootcamp repo + `bootcamp-submit` install.
- The "team-facing" expectations doc and the `bootcamp-submit` build brief the playbook mentions.
- Whether the Google Form write-up is still required alongside `bootcamp-submit`.
- A web-search API key (Tavily/Exa) through the bootcamp organisers, or accept the free DuckDuckGo fallback.
