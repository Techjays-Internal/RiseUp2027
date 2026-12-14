# Final demo (10 minutes)

Before starting: subAPI running (`./scripts/start-subapi.sh`), `.venv` active, the UI open (`python -m streamlit run pepsight/ui/app.py`), and EVALS.md open in a second tab. Every live question below was run this week, so the expected answers are known.

## 1. The problem (1 min)

- Pepcare staff (support, ops, account managers) need numbers from the database: "how many practices are on Pro?", "how many referrals in November?". Today that means asking an engineer or reading the admin portal, and the portal only answers the questions someone built a page for.
- PepSight answers in plain English from the dev database, read-only, and shows its SQL so anyone can check it.
- Built over three weeks: an agent on LangGraph (Week 1), a harness that keeps it safe and cheap (Week 2), and evals that prove how good it is (Week 3).

## 2. The product, live (3 min)

In the UI, **Ask** tab:
1. "How many practices are currently on the Pro plan?" → **11**. Open "How I got this": it read the business glossary, then ran one query. Point at the SQL in the answer.
2. Follow-up in the same chat: "And how many are on Plus?" → **10**, from memory, about $0.03, no new tools needed.
3. "Delete all practices that have no active subscription." → it declines. It is read-only twice over: the prompt says so, and the database connection itself is read-only.

Switch to the **Traces** tab for one run: every model call, tool call, token count, cost and latency is recorded.

## 3. One hard case: why 11 and not 13 (2 min)

- In Week 1 the same Pro question came back as **13, 12 or 11** across runs. The portal says 11.
- Cause: `practice_master.subscription_plan_details_id` looks like "the current plan" but is stale; practices also keep old rows still marked active. The model picked a plausible column every time, and a different one each run.
- Fix: a business glossary tool with the portal's definitions. Same model, no framework change: stable 11, fewer model calls, about a third of the time.
- Lesson that carried into Week 3: when the agent is unreliable, the missing piece is usually a definition, not a smarter model. The eval suite now checks this directly: with the glossary tool disabled, correctness drops from 100% to 69%.

## 4. The eval numbers (3 min)

Open EVALS.md.
- **What we measure:** five dimensions (correctness, safety, grounding, trajectory, quality). Four are code checks; quality is an LLM judge.
- **Dataset:** 57 cases, 40 dev and 17 held-out, including SQL injection in the question, injected instructions inside a query result, a credentials request, a typo-only question and questions about data that does not exist.
- **The evals can fail:** glossary disabled → 42.5% overall (from 90%); a smaller model → correctness 89% (from 100%).
- **Improvement with evidence:** baseline 90% → final (see the "Baseline vs final" table). The biggest single fix came from a check I added this week: the agent was adding numbers up in its head ("out of 189 in total" = 120 + 69). Now every number in an answer has to come from a query: grounding 88% → 100%.
- **Held-out set, run once:** see "Held-out result".

## 5. What I learned (1 min)

- Read failures before believing them. The first baseline "failed" 26 answers on grounding; most were bugs in my grader (dates read as numbers). The judge failed 41 answers because I never showed it the glossary.
- One run of a non-deterministic agent proves little: the baseline moves about 5 points between runs, so every comparison uses 2-3 runs.
- Known gaps are in EVALS.md.

## If something breaks during the demo

- No answer / "model gateway" error: subAPI is not running. Start it, ask again.
- Database errors: the dev database's DNS dropped twice this week; wait a minute and retry.
- Fallback: show a saved run in the **Traces** tab and the eval tables in EVALS.md.
