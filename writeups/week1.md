# Week 1 write-up: InsightPilot, "ask your data, skip the dashboard request"
Nikitha · Engineering track · POC: Shun, Arjun · Week 1: Agent frameworks

## 1. Framework used
**Other: Pydantic AI** (v2.78, Python). Also spiked **LangGraph**. Google ADK was shortlisted and
dropped (Gemini-first, while our model access is an OpenAI-compatible gateway). A hand-written
loop with no framework was built first, for comparison.

- **Model:** Claude (Sonnet) through **subAPI**, Arjun's local OpenAI-compatible gateway on a Claude
  Team login. No paid API key.
- **Why Pydantic AI over LangGraph:** both answered the test question exactly, with the same tool
  steps. Pydantic AI runs natively on Windows; LangGraph only ran inside WSL on this laptop (Windows
  Smart App Control blocked its compiled parts). Pydantic AI also validates tool arguments from type
  hints. Our agent is a single tool loop, so LangGraph's graph structure adds little. Full
  comparison in `DECISIONS.md` #8.

## 2. Real-time use case and architecture
- **Use case:** business users wait days for the BI team to build a report for a one-off question.
  InsightPilot answers plain-English questions ("net revenue by region last quarter?") **directly
  from the source tables that feed Power BI**. It returns the number, a short explanation, the SQL
  it ran (so a BI developer can verify it) and a suggested visual. It **replaces the ad-hoc report
  request**; monitoring dashboards stay. Data is synthetic and seeded (5 tables, ~57k rows).
- **Architecture:** Pydantic AI loop ⇄ Claude via subAPI, with 4 read-only tools:
  - `list_tables`, `describe_table`;
  - `get_metric_definitions`: a YAML **business glossary**, the Power BI semantic model rewritten
    for an AI (Net Revenue = excl. cancelled, minus discounts and refunds; AOV = DISTINCT orders);
  - `run_sql`: DuckDB, SELECT only.

  Every run writes a JSONL trace (model calls, tool calls, tokens, latency).

```
question → Pydantic AI loop ⇄ Claude (subAPI)
               │ tool calls
               ▼
   list_tables · describe_table · get_metric_definitions · run_sql (read-only)
               │                         │
          DuckDB source tables     metrics.yaml glossary
               ▼
answer + explanation + SQL + suggested visual      (every step → traces/*.jsonl)
```

## 3. What's working, plus latency and guardrail lessons
**Working**
- End-to-end agent: `python agent/app.py "question"`.
- **Golden set:** 14 cases, with answers *computed by SQL* from the glossary rather than typed
  by hand. It covers time phrases, double-count traps, rankings, a comparison, a rule exception,
  2 out-of-scope questions and 1 "delete data" request.
- **Score: 14/14 on two separate runs (28/28).** Refusals were checked by hand and are genuine.
- **Self-correction seen in the trace:** asked the glossary for "gross margin", got "no metric
  called 'gross margin'", retried with `gross_margin_pct`, and got the exact answer (Office
  Supplies 33.43%).

**Latency lessons** (measured over the 49 model calls in eval run 1)
- **99% of the time is the model**, not the tools: median 4.5 s per Claude call × ~4 calls ≈ 17 s
  per question, while tools take ~0.07 s. Speed work belongs on the model side (fewer steps,
  smaller context), not the database.
- **Tokens grow every step:** median 22.5k per question, 42k for a Q2-vs-Q3 comparison, because
  every step resends the whole conversation and table descriptions are the bulk.
- **Claude calls tools in parallel** (22 of 49 steps asked for several tools at once). The hand
  loop had to handle a *list* of tool calls; the framework does this for free.

**Guardrail lessons**
- **In place:** database opened read-only; SELECT/WITH-only check; 200-row cap; 8k-char result
  cap; 10-step limit; tool arguments validated by the framework; readable errors returned to the
  model instead of crashes (which is what makes self-correction possible).
- **The glossary is the real guardrail for correctness:** writing "exclude cancelled orders" and
  "count DISTINCT orders" there was enough, with no code-level enforcement needed.
- **Not yet (Week 2):** cost cap per question, prompt-injection test, retries/backoff when the
  model call fails, loop detection.

## 4. Where I need help / blockers
- **Tool calling through subAPI is emulated.** Frameworks that send `strict: true` tool schemas are
  rejected (Pydantic AI needed `strict=False`). Is anyone else seeing this, and is there a
  recommended setting?
- **No temperature control via subAPI**, so answers vary run to run. Are other people running
  evals 3× per case, or is there a better approach?
- **Windows Smart App Control** blocks unsigned compiled Python packages (LangGraph's dependencies;
  possibly other tools). WSL worked as a workaround. Is there guidance for engineers on Windows
  Home laptops?
- **Cost visibility:** subAPI reports tokens but not cost. For Week 2 cost tracking, which price
  sheet should we assume?

## 5. Fallback recording
A 2-minute screen recording is ready (kept locally, outside the repo): one live question with
tool steps, the trace timeline, a refused delete request, the self-correction trace and the eval
score. Steps are in `writeups/demo_script.md` section E.

## Repo pointers
`README.md` (problem, setup, run, evals, architecture) · `DECISIONS.md` (#1–#10, including the
framework comparison and reflection) · `agent/app.py` (agent) · `agent/raw_loop.py` (hand-written
loop) · `evals/` (golden set, runner, results) · `examples/sample_runs/` (3 saved traces)
