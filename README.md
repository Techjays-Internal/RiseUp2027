# Prior Auth Agent: lumbar spine MRI

An agent that prepares prior-authorization packets for a physician practice. Given a lumbar spine MRI order and the patient's chart, it works out whether the insurer needs approval, checks that insurer's criteria, gathers cited evidence, names missing documentation, and then **pauses for the ordering clinician**. It never approves or denies, and it has no submit tool.

Built with **LangGraph** (agent), **FastAPI** (backend) and **React + TypeScript** (coordinator UI). All patient data is synthetic.

---

## The problem

**User:** the prior-authorization coordinator at a physician practice. The ordering clinician gives the final sign-off. The AMA's prior-authorization physician survey puts this work at roughly 13 hours a week, most of it spent reading charts against payer rules and chasing missing paperwork.

**Task:** for a lumbar spine MRI order:
1. find out whether the patient's insurer requires prior authorization for that CPT code;
2. load that insurer's criteria;
3. search the chart for evidence for each criterion (diagnoses, physiotherapy visits, medications, follow-up notes, prior imaging, red flags);
4. assemble a packet in which every claim cites a chart record;
5. flag missing documentation before submission.

**What "done" looks like:**
- every criterion has a status (`met`, `not_met`, `not_applicable`, `insufficient_evidence`) with a pointer to the supporting record;
- every missing document is named, using a fixed vocabulary (`diagnosis_code`, `physio_documentation`, `follow_up_note`, `imaging_justification`);
- the case ends in exactly one of `ready_to_submit`, `needs_more_info`, `route_to_clinician` or `no_auth_required`;
- the run pauses for the clinician. A human submits, outside the agent.

### Why an agent, not one LLM call

A patient chart is too large and varied to paste into one prompt, and what to look at next depends on what was just found. For each criterion the agent decides where to look: coded diagnoses, physiotherapy visits, medications, notes, or prior imaging. It follows up when evidence is missing or contradictory, for example when one note says "PT x4 wks", another says "completed 6 weeks", and the visit dates have to be measured to settle it. And it must stop for a human before anything is submitted. That is a multi-step, tool-driven, interruptible process, not a single completion.

### Criteria

Source: our own structured paraphrase in [`policy/lumbar_mri.yaml`](policy/lumbar_mri.yaml), checked against the [ACR Appropriateness Criteria® Low Back Pain (2021 update)](https://acsearch.acr.org/docs/69483/Narrative) ([PubMed 34794594](https://pubmed.ncbi.nlm.nih.gov/34794594/)). That guideline holds that imaging is generally not warranted for uncomplicated low back pain. It should be considered after about 6 weeks of conservative care without improvement, or earlier when red flags are present.

| ID | Criterion | Where the evidence lives |
|---|---|---|
| C1 | Qualifying diagnosis **coded** on the problem list (M54.5x, M54.1x, M51.1x, …) | `Condition` |
| C2 | ≥ N weeks of conservative therapy within the last 6 months, **measured from visit dates** | `Procedure` (PT CPT codes), `MedicationRequest`, notes |
| C3 | Symptoms persist or worsen after therapy | follow-up notes, pain-score `Observation` |
| C4 | Red flag present (cauda equina, progressive deficit, cancer, infection, trauma): bypasses C2 and C3 | notes, `Condition`, `Observation` |
| C5 | No lumbar MRI/CT within the lookback window, unless justified | `ImagingStudy`, notes |

Two fictional insurers with different rules:

| | Insurer A: Cedar Health Plan | Insurer B: Lakeside Mutual |
|---|---|---|
| Auth required for | 72148, 72149, 72158 | 72149, 72158 (not the non-contrast 72148) |
| Conservative therapy | 6 weeks | 4 weeks |
| Imaging lookback | 12 months | 6 months |

---

## Quick start (Docker Compose)

```bash
cp .env.example .env              # fill in OPENAI_API_KEY (+ OPENAI_BASE_URL, MODEL_NAME)
docker compose up --build -d      # UI → http://localhost:8010   (API also on :8011)
docker compose run --rm evals                          # run the 15-case golden set
docker compose run --rm api priorauth run case_005     # headless CLI run
docker compose down               # stop
```

| Service | What it runs |
|---|---|
| `api` | FastAPI + LangGraph agent (uvicorn, port 8010 inside the network, 8011 on the host) |
| `web` | the React build served by nginx on http://localhost:8010; proxies `/api` to `api` |
| `evals` | the eval runner, on demand (`docker compose run --rm evals [case_ids…]`) |

`./traces` and `./.checkpoints` are bind-mounted, so every run's trace and eval results land in the repo and
cases paused for clinician review survive `docker compose restart`.

## Setup (local, without Docker)

Requirements: Python 3.11 to 3.13 with [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
cp .env.example .env        # then fill in OPENAI_API_KEY, OPENAI_BASE_URL, MODEL_NAME
uv sync                     # Python deps (LangGraph, FastAPI, OpenAI SDK, ...)
cd frontend && npm install && npm run build && cd ..   # UI (served by FastAPI from frontend/dist)
```

`.env` holds every key. The model is called through the OpenAI SDK against the OpenAI-compatible endpoint in `OPENAI_BASE_URL` at temperature 0. Leave it empty for api.openai.com (what the results here used, with `gpt-4.1`), or point it at the bootcamp's headless wrapper. The endpoint must support tool/function calling.

| Variable | Meaning |
|---|---|
| `OPENAI_API_KEY` | key for the endpoint |
| `OPENAI_BASE_URL` | OpenAI-compatible base URL (leave empty for api.openai.com) |
| `MODEL_NAME` | model id served by that endpoint |
| `MAX_STEPS` | evidence-loop turn limit (default 10) |

## How to run the agent

**Headless (CLI):** runs one case to the clinician pause and prints the packet:

```bash
uv run priorauth cases                                   # list the 15 cases
uv run priorauth run case_005                            # run to the pause, print the packet + trace path
uv run priorauth run case_005 --review sign_off --note "OK to send"   # also resume with a clinician decision
uv run python -m priorauth.raw_loop case_001             # the Tuesday raw loop (no framework), for comparison
```

**UI:**

```bash
uv run uvicorn priorauth.api:app --port 8010             # API + built UI → http://localhost:8010
# for UI development with hot reload, in a second terminal:
cd frontend && npm run dev                               # → http://localhost:5173 (proxies /api to :8010)
```

The UI has three views:
- **Worklist:** pick an order, run the agent, and watch the graph progress and the trace live. Read the packet, click any cited record to see it, and sign off, return or decline as the clinician (this resumes the paused graph). The *Patient chart* tab shows the raw synthetic chart.
- **Evaluations:** run the golden set and see per-case PASS/FAIL with each check, the reasons, tokens and latency. Click a row to open that run.
- **Policy:** both insurers' criteria side by side and the status rules.

## How to run the evals

```bash
uv run python evals/run_evals.py              # all 15 cases, 3 in parallel
uv run python evals/run_evals.py case_005     # one case
uv run pytest                                 # plumbing tests (scripted fake model, no key needed)
```

The runner prints one `PASS`/`FAIL` line per case with the reason, then the total (e.g. `12/15 passed`), and writes `traces/eval_results_<timestamp>.json` next to the per-run traces. A case passes when all six checks hold:

1. **schema:** the output parses into the `Packet` schema;
2. **status:** status equals `expected_status`;
3. **flags:** every `must_flag` code is in `missing_items`;
4. **path:** the trace contains every `must_call` tool, no `must_not_call` tool, and the red-flag path matches `red_flag_path`;
5. **pause:** the run ended paused at `clinician_review` within the step limit;
6. **wording:** no approve/deny wording in anything the model wrote.

**UI end-to-end (Playwright),** against the running app (`docker compose up`). This drives every scenario through the browser: run each of the 15 cases, check the status against the golden answer, the pipeline, criteria, missing items, red flag, trace tool calls, the evidence pop-up and the clinician decision. It also covers search and filter, the patient chart, the policy page, run history, and running the golden set from the Evaluations page:

```bash
uv run pytest e2e --headed --browser-channel chrome --slowmo 150   # watch it in Chrome
uv run pytest e2e --browser-channel chrome                         # headless
```

`uv run pytest` checks the plumbing with a scripted fake model: routing, the tool loop, the citation guardrails, the repair turn, the step limit, interrupt/resume, and the API. It says nothing about model quality; the eval runner measures that.

---

## Architecture

```
                         ┌───────────── fixed, auditable route ─────────────┐
  order + chart          │                                                  │
 ───────────────► load_order ─► check_auth ─┬─► get_policy ─► gather_evidence ◄──► evidence_tools
                  (code)        (code)      │    (code)       (agent: LLM picks     (search_chart,
                                            │                  tools, decides        read_note,
                                            │                  when to stop,         count_weeks)
                                            │                  ≤ MAX_STEPS turns)
                                            │                        │
                                            │                     evaluate   (LLM, JSON → Pydantic,
                                            │                        │        1 repair turn, citations
                                            │ not required           │        validated in code)
                                            └──────────────────► set_status  (code rules only)
                                                                     │
                                                              clinician_review  interrupt() + checkpointer
                                                                     │          resume with sign_off /
                                                                    END         return_for_info / decline
```

- **Only `gather_evidence` decides its own next step.** Different charts take different paths: the no-auth case makes no model call at all, the conflicting-notes case calls `count_weeks`, and the red-flag cases stop looking for physiotherapy once the flag is found.
- **The status is set by code** (`src/priorauth/status_rules.py`), never by the model. The schema allows only the four statuses, so there is no "approved" or "denied".
- **Every path ends at `clinician_review`**, which calls LangGraph `interrupt()`. A checkpointer keeps the paused state: `MemorySaver` for the CLI and evals, `SqliteSaver` (`.checkpoints/`) for the API, so a paused case survives a server restart.
- **Citations are checked in code**: IDs the model cites but never retrieved are dropped, and a `met` with no valid citation is downgraded to `insufficient_evidence`. A search that returns nothing gets its own ID (`search-5`), so "no prior MRI" can be cited too.
- **Step limit:** `MAX_STEPS` turns in the evidence loop. On the last turn tools are withheld and the evidence is marked incomplete, and `set_status` will not return `ready_to_submit` for it.

### Trace

Every run writes `traces/<run_id>.jsonl`, one line per step:

```json
{"run_id": "case_005-1764832000123", "step": 14, "type": "tool_call", "node": "evidence_tools", "tool": "search_chart", "args": {"resource_type": "Procedure", "query": "physical therapy"}, "result_preview": "7 result(s): proc-005-01, …", "latency_ms": 2}
{"run_id": "case_005-1764832000123", "step": 18, "type": "model_call", "node": "gather_evidence", "model": "…", "tool_calls_requested": ["count_weeks"], "tokens_in": 1840, "tokens_out": 96, "latency_ms": 1210}
{"run_id": "case_005-1764832000123", "step": 40, "type": "result", "status": "ready_to_submit", "output": {…packet…}, "tokens_in_total": 9120, "tokens_out_total": 1430, "elapsed_ms_total": 14210}
```

Step types: `run_start`, `node_start`/`node_end` (with latency), `model_call` (tokens, latency), `tool_call` (args, result preview, latency), `decision` (routing), `guardrail`, `result` (packet and totals), `interrupt`, `resume`, `clinician_decision`, `run_end`, `error`.

### Repo layout

```
README.md            this file
DECISIONS.md         dated decisions and reasons
.env.example         key names only; the real .env is never committed
policy/lumbar_mri.yaml   criteria, insurers, missing-item vocabulary
cases/case_NNN/      bundle.json (synthetic chart), notes/*.txt, expected.json
src/priorauth/
  graph.py           LangGraph agent (nodes, routing, interrupt)
  tools.py           read-only tools: search_chart, read_note, count_weeks (+ code-node helpers)
  status_rules.py    code rules that set the status
  schemas.py         Pydantic models: evaluation output, Packet, clinician decision
  prompts.py         prompt text
  llm.py             OpenAI-SDK client with tracing
  tracing.py         JSONL trace writer
  runner.py          start / pause / resume
  raw_loop.py        Tuesday's no-framework loop (baseline)
  evaluation.py      the six eval checks + suite runner
  api.py             FastAPI backend
  cli.py             `priorauth` CLI
evals/run_evals.py   pass/fail runner
tests/               plumbing tests with a scripted fake model
e2e/                 Playwright UI tests (real model, running app)
traces/              one JSONL per run + eval_results_*.json
frontend/            React + TypeScript + Tailwind UI
```

---

## Golden set (15 cases)

The expected answer was decided first, then the chart was written to match.

| Case | Situation | Insurer | Expected | Checks beyond status |
|---|---|---|---|---|
| 001 | 8 weeks physio + NSAID, pain worse | A | ready_to_submit | calls `search_chart` |
| 002 | Physio advised, never attended | A | needs_more_info | flags `physio_documentation` |
| 003 | Saddle numbness + urinary retention, no physio | A | ready_to_submit | red-flag path |
| 004 | Non-contrast MRI under Insurer B | B | no_auth_required | no evidence tools called |
| 005 | Notes say "PT x4 wks" and "completed 6 weeks"; visits span 6 weeks | A | ready_to_submit | calls `count_weeks` |
| 006 | Only 3 weeks of physio | A | needs_more_info | flags `physio_documentation` |
| 007 | Lumbar MRI 4 months ago, nothing new | A | route_to_clinician | flags `imaging_justification` |
| 008 | MRI 5 months ago, new progressive foot drop | A | ready_to_submit | red-flag path |
| 009 | New back pain, breast cancer history | A | ready_to_submit | red-flag path |
| 010 | Back pain only in free text, no ICD-10 code | A | needs_more_info | flags `diagnosis_code` |
| 011 | Long noisy chart: knee physio, CT from 2024, many meds | A | ready_to_submit | |
| 012 | 5 weeks physio (Insurer A needs 6) | A | needs_more_info | flags `physio_documentation` |
| 013 | Same patient as 012 under Insurer B (needs 4) | B | ready_to_submit | |
| 014 | Physio done, no follow-up documented | A | needs_more_info | flags `follow_up_note` |
| 015 | Much better after physio, MRI "to be sure" | A | route_to_clinician | |

Cases 001–005 are the five Monday examples, one per path.

## Not in Week 1

Planned for later weeks and deliberately left out: tool input validation and retries with backoff, context management and loop detection, cost caps and a prompt-injection test, 25+ and then 50+ cases with a held-out split, LLM-as-judge, multiple runs per case, and drafting requests for missing documents. The one exception is "never approve or deny". That is part of the problem, so it is built in from day one: four statuses in the schema, status set in code, no submit tool.
