# Web Research & Synthesis Agent

An AI agent that answers research questions by searching the web, reading sources, and
writing a short report in which every claim is cited to a page it actually read.

> RiseUp 2027 Engineering Bootcamp - Week 1 (Frameworks)

---

## 1. Problem statement

### Who the user is
An analyst, product manager, or engineer who needs a **trustworthy, sourced answer** to a
research question - for example, *"Which vector database should a small team use for a RAG
app?"* - and does not want to spend an hour opening tabs and cross-checking pages.

### The task
Given a question in plain language, the agent:
1. breaks it into sub-questions,
2. searches the web for each,
3. reads the most relevant pages,
4. notices gaps or disagreements and searches again if needed,
5. writes a Markdown report: summary, key findings with inline citations `[1]`, a note on
   conflicting/uncertain evidence, and a numbered source list.

### What "done" looks like
A run is successful when:
- every factual claim in the report has a citation;
- **every cited source is a page the agent actually fetched** (no invented sources - enforced
  in code by `write_report`);
- the report uses **at least 3 independent sources** (different websites) when the question allows;
- if the web does not contain a reliable answer, the report **says so** instead of guessing;
- the run finishes within the step limit (`MAX_STEPS`) and page budget (`MAX_PAGES`).

### Why this needs an agent, not a single LLM call
A single LLM call can only answer from the model's training data, which is frozen at a cutoff
date and cannot be cited. This task needs **live web content**, and the right pages cannot be
known in advance: which pages are worth reading depends on what the search returns, and whether
more searching is needed depends on what those pages say (a gap, a conflict, a newly discovered
option). That **observe -> decide -> act** cycle, with a different path for every question, is
exactly what an agent loop provides; a fixed script or one-shot prompt cannot adapt like that.

### 5 example inputs and expected behaviour

| # | Type | Example question | Expected behaviour |
|---|---|---|---|
| 1 | Simple fact | "What is the latest stable version of Python and when was it released?" | 1-2 searches, reads the official python.org page, short answer citing it. Few steps. |
| 2 | Comparison | "Compare Qdrant, Pinecone and pgvector for a small RAG app: pricing, hosting, ease of use." | Searches each option separately, reads official pages plus at least one independent comparison, ends with a comparison table and a recommendation, 3+ distinct sources. |
| 3 | Recent / changing info | "What new features were announced in the most recent Kubernetes release?" | Searches for the current release, prefers official release notes / changelog, mentions the version and date so the reader can judge freshness. |
| 4 | Vague question | "Is serverless worth it?" | States its interpretation (e.g. cost and operations trade-offs for web backends), covers pros and cons from several sources, and notes that the answer depends on workload. |
| 5 | No reliable answer | "What was the exact revenue of Acme Widgets Pvt Ltd in March 2026?" (private, obscure company) | Searches, finds no reliable source, and reports **insufficient evidence** clearly - does **not** invent a number. |

## Architecture

The agent is a **LangGraph state graph** (`research_agent/graph_agent.py`). Claude decides *what*
to do next; our code runs the tools and enforces the limits.

```
                 ┌──────────────────────────── report not saved yet ─────────────────┐
                 ▼                                                                    │
  question → [agent] ── asked for tools ──→ [tools] ── report saved / step limit ──→ END
     (START)   │  │                         web_search   (DuckDuckGo)
               │  │                         fetch_page   (httpx + trafilatura, page budget)
               │  │                         write_report (validates citations + sources)
               │  └─ answered in plain text → [nudge] "use write_report" ──→ [agent]
               └─ refusal / max_tokens / step limit / 2 nudges ──→ END

  every node ──→ Tracer ──→ traces/<run_id>.jsonl ──→ show_trace.py, evals/run_evals.py
```

| Part | Role |
|---|---|
| **State** | messages, step count, nudges, pages fetched, report path - flows through every node |
| **agent** node | one Claude call (system prompt + full conversation + 3 tool schemas) |
| **tools** node | runs the requested tools; their results go back to Claude as tool results |
| **Routing** | the guards: step limit, refusal/max_tokens, stop when the report is saved |
| **write_report** | the quality gate: rejects sources never fetched, `[n]` without a source, and reports citing fewer than `MIN_DOMAINS` websites |

---

## 2. Setup

Requirements: Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone <repo-url>
cd "Web Research & Synthesis Agent"
uv sync                       # creates .venv and installs dependencies
copy .env.example .env        # Windows (macOS/Linux: cp .env.example .env)
# open .env and paste your Anthropic API key
uv run python scripts/check_setup.py
```

`check_setup.py` verifies that `.env` exists, the API key works, and web search is reachable.
No search API key is needed (search uses DuckDuckGo).

## 3. Running the agent

```bash
uv run research "Compare Qdrant, Pinecone and pgvector for a small RAG app"
```

This runs the **LangGraph agent** (`research_agent/graph_agent.py`). The terminal shows every
step: each model call (latency, tokens, stop reason), each tool call Claude requested with a
summary of its result, and a final run summary. Outputs:

- **Report:** `outputs/<timestamp>-<title>.md` (cited Markdown, sources validated)
- **Trace:** `traces/<run_id>.jsonl` (see below)
- **Exit code:** 0 if a report was saved, 1 otherwise

Settings come from `.env` and can be overridden per run (bash: `MAX_STEPS=5 uv run research "..."`,
PowerShell: `$env:MAX_STEPS=5; uv run research "..."`):

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_MODEL` | `claude-opus-5-5` | model used for every call |
| `MAX_STEPS` | 15 | maximum model calls per run |
| `MAX_PAGES` | 8 | maximum pages `fetch_page` may read per run |
| `MIN_DOMAINS` | 3 | different websites a report must cite (unless it says "insufficient evidence") |

The hand-written loop from the framework comparison is still available:

```bash
uv run research --raw "your question"
```

### Traces

Every run writes a step-by-step trace to `traces/<run_id>.jsonl` (one JSON event per line):

| Event | Contents |
|---|---|
| `run_start` | question, model, limits, effort |
| `model_call` | step, latency, input/output tokens, estimated cost, stop reason, Claude's text, tools requested |
| `tool_call` | step, tool name, full input, full result, error flag, latency |
| `run_end` | why it stopped, steps, tool calls/errors, pages read, total tokens, cost, time, report path |

View a trace as a timeline:

```bash
uv run python scripts/show_trace.py              # latest run
uv run python scripts/show_trace.py --full       # include tool results
uv run python scripts/show_trace.py traces/<file>.jsonl
```

Cost is an estimate from the price table in `research_agent/tracing.py`.

To try the tools by hand without the agent:

```bash
uv run python scripts/try_tools.py "qdrant vector database features"
```

## 4. Running the evals

The golden set is `evals/cases.jsonl`: **13 questions** covering simple facts, comparisons,
recent info, a vague question, explanation, how-to, conflicting evidence, a numeric fact,
two "no reliable answer" cases and a false premise. Each case lists the checks it must pass.

```bash
uv run evals                              # run all 13 cases (real API calls; ~10-15 min)
uv run evals --only acme-no-answer        # one or more cases, comma-separated ids
uv run evals --category comparison        # one category
uv run evals --verbose                    # also show the agent's step-by-step output
uv run evals --regrade evals/results/<file>.json   # re-grade saved runs - free, no API calls
```

The runner calls the same `run_research()` the CLI uses, then grades the run's **trace**
with plain Python checks (no LLM judge). A case passes only if all its checks pass.

| Check | What it verifies |
|---|---|
| `report_saved`, `within_limits` | *(every case)* a report was saved within `MAX_STEPS` |
| `cites_fetched`, `has_citations` | *(every case)* report has `[n]` citations and every source was actually fetched |
| `min_sources`, `min_domains` | enough sources / distinct websites |
| `independent_source` | comparisons cite at least one non-vendor page |
| `source_domain_any` | an official source was used (e.g. python.org) |
| `keywords_all/any`, `regex`, `has_table` | expected content is in the report |
| `says_insufficient`, `no_money_figure`, `forbid_regex` | no-answer cases admit it and invent no figure |
| `min_searches`, `max_steps` | effort: tried enough searches / didn't waste steps |

Output: a pass/fail table with steps, pages, cost and time per case, the most-failed checks,
and `evals/results/<timestamp>.json`. Runs that **crash** (network/API errors) are retried once
and then shown as `ERROR` - excluded from the score, because they say nothing about the agent.
A note `maybe DuckDuckGo` flags failures where searches came back empty.

### Evidence included in this repo

All run artifacts are committed on purpose (only `.env` is excluded):

| What | Where |
|---|---|
| Eval results, before the fix: 8/13 (9/13 after a grader fix) | `evals/results/20261204-122819.json` |
| Eval results, after the fix: 13/13 | `evals/results/20261204-125419.json` |
| Every report the agent wrote | `outputs/` |
| A step-by-step trace for every run (including spikes and failed runs) | `traces/` |

Good example runs from the 13/13 eval:

- Comparison: [report](outputs/20261204-124746-qdrant-vs-pinecone-vs-pgvector-for-a-small-rag-app.md), [trace](traces/20261204-124654-ca007a.jsonl)
- No reliable answer: [report](outputs/20261204-125324-acme-widgets-pvt-ltd-revenue-march-2026.md), [trace](traces/20261204-125250-2658f8.jsonl)
- False premise: [report](outputs/20261204-125419-python-4-0-and-type-hints-false-premise.md), [trace](traces/20261204-125339-d92ec7.jsonl)

View any trace with `uv run python scripts/show_trace.py traces/<file>.jsonl`.

---

## Project layout

```
research_agent/
  cli.py              `uv run research` entry point (--raw for the hand-written loop)
  graph_agent.py      THE AGENT: LangGraph graph (state, nodes, routing guards)
  prompts.py          system prompt shared by both agent versions
  config.py           settings loaded from .env (model, step limit, page budget)
  raw_loop.py         the agent loop written by hand with the Anthropic SDK (no framework)
  tracing.py          Tracer: writes traces/<run_id>.jsonl; cost estimate; load_trace()
  tools/
    search.py         web_search   - find candidate pages (DuckDuckGo)
    fetch.py          fetch_page   - download a page, extract readable text (httpx + trafilatura)
    report.py         write_report - validate citations and save the final report
    context.py        per-run state shared by tools (pages fetched, budget)
    __init__.py       tool registry: schemas sent to Claude + name -> function map
scripts/
  check_setup.py      verify .env, API key and search
  try_tools.py        run each tool manually to see what Claude would receive
  show_trace.py       print a trace file as a readable timeline
evals/
  cases.jsonl         golden set: 13 questions + the checks each must pass
  run_evals.py        `uv run evals`: run the agent per case, grade its trace, print/save results
  results/            saved eval results (before/after the fix)
spikes/
  langgraph_spike.py  framework comparison: LangGraph loop + web_search (throwaway)
  pydanticai_spike.py framework comparison: PydanticAI loop + web_search (throwaway)
traces/               one JSONL trace per run
outputs/              every report the agent produced
DECISIONS.md          dated decision log
```
