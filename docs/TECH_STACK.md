# Tech stack

| Layer | Choice | Why (details in [DECISIONS.md](../DECISIONS.md)) |
|---|---|---|
| LLM gateway | **subAPI** (local, `127.0.0.1:8787`, Node 22) | Required by the bootcamp. Runs requests through the Claude Code CLI login, so no API key |
| Model | `claude` → Sonnet, low effort | Cheapest default on the subscription window |
| Language | **Python 3.12**, packages via **uv** | Best agent and scraping ecosystem, quick setup |
| LLM client | **`openai` SDK** (`max_retries=0`, `timeout=150`) | subAPI speaks OpenAI Chat Completions |
| Agent framework | **Pydantic AI** (`OpenAIChatModel`) | Validates tool args (subAPI doesn't); structured output through a tool; `WrapperModel` for tracing |
| Baseline | Hand-written loop (`raw_loop.py`) | Week 1 asks for it; also the comparison point |
| Page parsing | **BeautifulSoup** (+ `httpx` ready for live sites) | Deterministic parsing in code; the LLM only judges |
| Data | Mock store directory (`stores.json`) + mock HTML sites | Fixed ground truth for evals; synthetic data only |
| Booklet | **Jinja2** HTML template → PDF via **Playwright** (Chromium) | CSS highlighting; no system libraries; Playwright also handles JavaScript sites later |
| Tracing | Own JSONL tracer (`traces/<run_id>.jsonl`) | Every model and tool call with tokens and latency, readable without a service |
| Evals | Python pass/fail runner (`evals/run.py`) | Grades what went into the booklet, not the agent's summary |
| Tests | **pytest**, offline with Pydantic AI `FunctionModel` | Deterministic replays of LLM failures, no subAPI needed |
| Config | `.env` via python-dotenv | Keys never in code |
| Repo | GitHub, private: Althaf-Moideen/rise-up-2027-poc | Techjays account |

## Not used, and why

| Option | Reason |
|---|---|
| Anthropic SDK directly | subAPI only speaks OpenAI Chat Completions |
| OpenAI Agents SDK | Defaults to the Responses API (subAPI returns 501); would need its Chat Completions mode |
| LangGraph | More boilerplate than a linear tool loop needs in week 1. Reconsider if week 2 guards need branching |
| WeasyPrint for PDF | Needs Pango and other system libraries; Playwright was already needed |
| Gemini key | Can't go through subAPI. Gemini's OpenAI-compatible endpoint could be swapped in via `.env` as a fallback |
| Live retail sites for evals | Mostly 403 or JavaScript plus anti-bot; offers change daily (see [RESEARCH.md](RESEARCH.md)) |

## Versions used (4 Dec 2026)

Python 3.12 · uv 0.13.7 · Node 22.23 (for subAPI) · Claude Code 2.1.280 · openai 3.63 ·
pydantic-ai-slim 2.78 · playwright 1.65 · beautifulsoup4 4.15 · httpx 0.29 · jinja2 3.1.
