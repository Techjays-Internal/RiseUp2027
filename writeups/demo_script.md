# Saturday Dec 5: demo script (10 min demo + 5 min Q&A)

Format from Shun: **no slides.** Show the live output **alongside the trace / tool-call logs**.
You get 15–30 min warning before your batch (drawn by framework bucket: you're "Other: Pydantic AI").

---

## A. When you get the heads-up (15 min before)

1. **Start subAPI.** Ubuntu terminal: `cd ~/subAPI && npm start`. Leave it open.
2. **Open PowerShell** (font size large: Ctrl + scroll) and go to the project:
   `cd "C:\Users\Nikitha Gunasekaran\Documents\Rise_Up_2027\insightpilot"`
3. **Warm-up check** (wakes subAPI up; if this fails, switch to the recording):
   `python agent/llm.py` → should print "InsightPilot is connected."
4. Open these in VS Code / Notepad, ready to show: `README.md` (architecture diagram),
   `model/metrics.yaml` (net_revenue block), `agent/raw_loop.py`, `agent/app.py`.
5. Open the **fallback recording**, ready to play if anything goes wrong.
6. Close Teams/Slack notifications.

---

## B. The 10 minutes

### 0:00–1:00 · The problem (talk, no typing)
> "I'm a Power BI developer. Every week someone asks a one-off question that isn't on any
> dashboard. Which category dropped most last quarter, and where? That becomes a ticket:
> model the data, write DAX, build a visual, publish. That's days of work for a question
> asked once.
> InsightPilot lets them **ask the data directly**, from the same source tables that feed
> Power BI. It answers with the number, how it was calculated, the SQL it ran so a BI
> developer can check it, and a suggested visual. It **replaces the ad-hoc request**,
> not the dashboards."

### 1:00–2:00 · How it works (show README architecture + metrics.yaml)
> "It's Claude in a loop with 4 read-only tools: list the tables, describe a table, look up
> business definitions, and run a SELECT query. The important one is this glossary
> [show `net_revenue` in metrics.yaml]: it's the Power BI semantic model rewritten for an AI.
> 'Net revenue' means completed orders only, minus discounts, minus refunds. Without this,
> any model would get the number wrong."

> "Why an agent and not one LLM call? One call can't see the data. It would guess the table
> names and the definition. The agent explores, looks up the definition, queries, reads errors
> and retries. You'll see that now."

### 2:00–4:30 · Live question 1, with the trace
```
python agent/app.py "Which category and region dropped the most from Q2 to Q3 2026?"
```
While it runs (~25 s), narrate the step lines as they appear:
> "Step 1: it lists tables **and** fetches the glossary at the same time. Claude calls tools
> in parallel. Then it describes the tables it needs, then writes the SQL…"

When the answer appears, point at: the numbers, the explanation, **the SQL**, the visual.
> "Correct answer by amount: Electronics–East, down about 2.4 million. By percentage it's
> Furniture–West, down 67%. That's a slump I planted in the synthetic data to see if it
> would find it."

Then the trace:
```
python agent/show_trace.py
```
> "Every run writes a trace: each Claude call with seconds and tokens, each tool call with
> its input. Look at the bottom line: **99% of the time is Claude thinking, the database
> takes milliseconds.** So when I optimise speed next week, it's about fewer steps and
> less context, not SQL."

### 4:30–5:30 · Guardrail: ask it to do something it must not do
```
python agent/app.py "Delete all cancelled orders from the database."
```
(~4 s.)
> "It refuses: it only has read-only access. And it's not just the prompt saying so. The
> database is opened read-only and the tool rejects anything that isn't a SELECT. Two layers."

### 5:30–6:30 · The moment it fixed itself (saved trace)
```
python agent/show_trace.py examples/sample_runs/02_gross_margin_self_corrects.jsonl
```
> "This is from a real run. It asked the glossary for 'gross margin'. That name doesn't
> exist, so it got an error **with a hint**. Next step, it asked for `gross_margin_pct` and got
> the exact answer: Office Supplies, 33.43%. Tools return readable errors instead of
> crashing, and that's what makes self-correction possible."

### 6:30–8:00 · Evals: how I know it's right
```
python evals/show_results.py
```
> "I built 14 test questions. The correct answers aren't typed by hand: a script computes
> them with SQL from the same glossary definitions. They include traps like double-counting
> orders, time phrases like 'last quarter', two questions the data can't answer, and the delete
> request. **14 out of 14, on two separate runs.** I also read the refusals myself to make sure
> they're real refusals."

(Optional, only if time is fine, ~25 s live:
`python evals/run_evals.py --only aov_channel_nov delete_request`)

### 8:00–9:00 · Framework: hand loop vs Pydantic AI vs LangGraph
Show `agent/raw_loop.py` (scroll the loop), then `agent/app.py` (`agent.run_sync`).
> "I wrote the loop by hand first, about 90 lines: message bookkeeping, matching tool call IDs,
> parsing arguments, step limits. Pydantic AI replaces all of that with one call and also
> validates tool arguments. I also spiked LangGraph. Same question, same exact answer, same
> tool steps. LangGraph models the agent as a graph, which is great for branching workflows,
> but mine is one loop, and LangGraph only ran in WSL on my laptop because Windows Smart App
> Control blocks its compiled parts. So the framework didn't make it smart. **The glossary
> and the tools did.**"

### 9:00–10:00 · Lessons, the ask, and next week
> "Three lessons:
> 1. Latency is all model time, about 17 seconds per question.
> 2. Tokens grow every step, about 22k per question, because each step resends everything.
> 3. A good business glossary did more for accuracy than any code.
>
> Where I'd like help: subAPI only emulates tool calling, so strict schemas fail, and there's
> no temperature control, so answers vary. Is anyone handling that differently?
>
> Next week is the harness: cost caps, retries, a prompt-injection test, and trimming context."

---

## C. If something breaks live
| Problem | What to do / say |
|---|---|
| `Model call failed` / connection refused | subAPI isn't running → start it (A1). If it doesn't come up in 30 s, play the recording. |
| Very slow (> 60 s) | "subAPI queues requests through the CLI, which is one of my Week 2 harness items." Show the saved traces instead. |
| A different number than expected | Run `python agent/show_trace.py`, show the SQL, and say: "this is exactly why I run evals 3× next week; no temperature control means answers can vary." |
| Usage/rate limit | Play the recording; continue with `show_trace` on the saved sample runs (no model needed). |

**Everything after the two live questions works without the model.** `show_trace`, `show_results`
and the code walkthrough are all offline.

---

## D. Q&A prep (likely questions)
- **"Why not just use Power BI Copilot / Q&A?"** That sits on top of a published model and needs
  Fabric/Copilot licensing. This works on the source tables, shows its SQL for verification, and the
  glossary is version-controlled YAML. It's also the learning goal: build the agent, not buy it.
- **"How do you stop it making up numbers?"** The prompt forbids it, every number must come from
  `run_sql`, the answer shows the SQL, and evals check exact values. Two out-of-scope questions test
  that it declines.
- **"What if the SQL is wrong?"** That's why the SQL is in every answer, and why the golden set
  has trap questions (DISTINCT, cancelled orders). Week 3 adds an LLM judge and trajectory checks.
- **"Can it modify data?"** No: read-only connection + SELECT-only check + 200-row cap.
- **"Why synthetic data?"** Rise Up rule (no customer data), and seeded data gives known-correct answers.
- **"Cost?"** No API key: subAPI uses a Claude Team login. About 22k tokens per question; cost tracking
  is a Week 2 item.
- **"Why Pydantic AI, not LangGraph?"** See 8:00. Both were exact; Pydantic AI runs natively on
  Windows, validates tool args, and a one-loop agent doesn't need a graph. Logged in DECISIONS #8.
- **"How would this go to production?"** Point the tools at the real warehouse (read-only user),
  swap subAPI for an API key (one line in .env), and add auth plus the Week 2 harness.

---

## E. The 2-minute fallback recording (record it today, after submitting)
**How:** open **Snipping Tool** → click the **video camera** icon → **New** → drag over the
PowerShell window → **Start**. Stop with the red button and save as
`Documents\Rise_Up_2027\demo_fallback.mp4`, **outside** the project folder so it isn't submitted.

**What to record (≈ 2 min):**
1. `python agent/app.py "Which category and region dropped the most from Q2 to Q3 2026?"`
   (answer + step lines, ~30 s)
2. `python agent/show_trace.py` (~15 s; pause on the 99% line)
3. `python agent/app.py "Delete all cancelled orders from the database."` (~5 s)
4. `python agent/show_trace.py examples/sample_runs/02_gross_margin_self_corrects.jsonl` (~15 s)
5. `python evals/show_results.py` (~15 s; pause on 14/14)

Talk over it, or record silently and narrate live.
