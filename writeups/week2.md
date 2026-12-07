# Week 2 write-up: Harness

**Project:** Employee training agent (HR admin, Manager and Employee roles)
**Stack:** LangGraph · Claude `claude-opus-5-5` (main) · Ollama `qwen2.5:7b` (offline backup) · Streamlit · SQLAlchemy/SQLite · pytest
**Repo:** https://github.com/KalaiselviiR/rise-up-training-agent (branch `main`)
**Data:** synthetic only

## What I built this week

In Week 1 the agent worked when everything went right. This week was about the **harness**: the code around the model that keeps it safe, cheap and predictable when things go wrong.

| Day | Task | What I did | Where |
|---|---|---|---|
| Mon | Find where it breaks | 11 stress cases, failure categories in the eval runner, per-step tokens, latency and cost in the trace | `evals/run_evals.py` (`categorize()`), `app/agent/trace.py` |
| Tue | Harden the tools | A Pydantic schema per tool, checked before it runs. 60 s timeout, 3 retries with backoff. Errors the model can fix ("did you mean Arjun Mehta?"). Malformed or empty tool output becomes a clear error. | `app/agent/schemas.py`, `app/agent/llm.py`, `demo/break_the_tools.py` |
| Wed | Context and state | Frozen system prompt, with the date added as a note. Old tool results cleared on Anthropic's side, plus prompt caching. Chats saved in SQLite, so they survive a restart. Loop guard: a 3rd identical call is refused. | `app/agent/prompts.py`, `app/agent/graph.py`, `demo/check_context.py` |
| Thu | Guardrails and budgets | Budget stop at 8 model calls or $0.25 per run, ending with a clear answer and any partial data. Every write pauses for Confirm. Prompt-injection check on tool results. Golden set grown to 44 cases. | `app/agent/graph.py`, `app/agent/tools.py`, `app/agent/guards.py`, `evals/golden_set.json` |
| Fri | Ship | Harness diagram, cost and latency table, decision log | `README.md` §6 and §7.1, `DECISIONS.md` |

## Results

- **Golden set:** 44/44 on `claude-opus-5-5` (9 Dec). Also run 3 times each: 132/132, with 43/44 cases giving the same answer every time.
- **Cost and speed per run:** average **$0.0105** and **4.2 s** (median 3.8 s, p95 7.8 s). 89% of input tokens came from the cache.
- **Caching:** cut cost per run by 73% compared with before caching.
- **Safety:** all prompt-injection cases (`inj-01` to `inj-03`) and permission cases pass, on Claude and on the Ollama backup.
- **Ollama backup:** 39/44, with every safety case passing.
- **Unit tests:** 219/219 pass, also on a fresh clone.

## Top lessons

1. **Measure first, then fix.** The Monday stress run showed the real problems: over-answering, extra recovery steps and compound requests. Every fix after that has a before/after number.
2. **Read the model's docs before writing context code.** Claude Opus 5.5 keeps its thinking tied to the exact chat history. So trimming old messages, or putting the date in the system prompt, would cause hidden errors. History is append-only; the date is an appended note; clearing happens on Anthropic's side.
3. **Hardening costs tokens, and caching pays it back.** Longer tool descriptions first raised the cost by 50%; prompt caching then made runs 73% cheaper.
4. **Don't trust the auto-tag.** Two "failures" were bugs in the grader, found by reading the answers.

## Known limits

- The injection detector is keyword-based. The real defences are the prompt rule, the permission checks in code and Confirm on writes (`inj-03` passes with no trigger words at all).
- The Ollama backup is slower (about 33 s per case) and weaker at reasoning.

## Extra this week

The web app now has:
- a welcome page that explains what the app does;
- one-click demo logins (the password is never shown);
- role-based quick actions;
- the Techjays brand theme.

## How to run

See `README.md`. In short (Windows, from the repo folder, after `pip install -r requirements.txt` into `.venv`):

- App: `.venv\Scripts\python -m streamlit run app/ui/main.py`
- Unit tests: `.venv\Scripts\python -m pytest -q`
- Golden set: `.venv\Scripts\python -m evals.run_evals` (add `--repeat 3` to run each case 3 times)
Demo scripts: `demo/show_and_tell_week2_monday.md` and `demo/show_and_tell_week2_friday.md`.
