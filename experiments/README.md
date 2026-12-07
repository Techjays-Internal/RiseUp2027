# Wednesday: Agent Framework Spikes

Throwaway experiments that compare **LangChain**, **standalone LangGraph** and **CrewAI** against Tuesday's raw agent loop (`backend/src/`). Nothing in `backend/` was changed. The decision and results are recorded in [`DECISIONS.md`](../DECISIONS.md) (2026-12-03) and [`RESULTS.md`](RESULTS.md).

## What is the same for every spike

| | Source |
|---|---|
| Endpoint, model, API key, timeouts | `config.load_settings()` (`.env`) |
| MFapi.in data layer | `tools.mutual_fund_tools.MutualFundTools` |
| Tool descriptions | `tools.definitions` |
| System prompt | `agent.agent_loop.SYSTEM_PROMPT` |
| Question | `evals/test_cases.json` → `T3_multi_tool` |
| Trace format | `experiments/common.py` → `SpikeTrace`, filled from each framework's own hooks |

## Layout

| File | What it is |
|---|---|
| `common.py` | Shared setup and the uniform `SpikeTrace` |
| `langchain_spike/agent.py` | `create_agent` + `ChatOpenAI` + `@tool`, `ModelCallLimitMiddleware`, callback tracing |
| `langgraph_spike/agent.py` | `StateGraph` + OpenAI SDK (via Tuesday's `LLMService`), Tuesday's `ToolRegistry` for validation, no LangChain imports |
| `crewai_spike/agent.py` | `Agent`/`Task`/`Crew` + `BaseTool`; variants `single` (one analyst) and `multi` (researcher → writer); event-bus tracing |
| `run_comparison.py` | Runs scenarios S1–S4 for one framework |
| `RESULTS.md` | Measured results |

## Install

```bash
.venv/bin/pip install -r experiments/requirements.txt
```

## Run

Start the subAPI gateway first (`npm start` in the subAPI project). Then, from the repository root:

```bash
.venv/bin/python experiments/run_comparison.py --framework langchain
.venv/bin/python experiments/run_comparison.py --framework langgraph
.venv/bin/python experiments/run_comparison.py --framework crewai          # single agent
.venv/bin/python experiments/run_comparison.py --framework crewai-multi    # researcher -> writer
.venv/bin/python experiments/run_comparison.py --framework langgraph --scenarios S1
```

| Scenario | What it does |
|---|---|
| S1 | "Find HDFC Top 100 Fund and tell me its latest NAV." with a limit of 5 model calls |
| S2 | Sends invalid arguments through the framework's tool layer (no model call) |
| S3 | Same question with MFapi.in unreachable (`MFAPI_BASE_URL=http://127.0.0.1:9`) |
| S4 | Same question with the limit lowered to 2 model calls |

Traces are written to `traces/experiments/` (git-ignored). The CrewAI spike disables CrewAI telemetry and cloud tracing for its own process (`CREWAI_DISABLE_TELEMETRY`, `OTEL_SDK_DISABLED`, `CREWAI_TRACING_ENABLED=false`).
