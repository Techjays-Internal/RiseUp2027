---
tags:
  - rise-up-2027
  - standup-copilot
  - research-agent
  - week-2
created: 2026-12-05
updated: 2026-12-05
---

# Research Agent (Ask)

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]]

Standup Copilot's second agent. You ask a question about past standups, and it investigates every archived transcript and returns a report where **every claim cites a meeting, a line and an exact quote**.

## Why
The extraction agent finishes in about 2 model calls and barely plans. A research question ("Why is the payments launch late?") needs real agent behaviour:
- planning, and searching with several wordings;
- reading around hits and following leads;
- comparing meetings in date order;
- saying "no record" instead of guessing.

That gives Week 2 (harness) and Week 3 (evals) real work. Jetrix was ruled out as a data source. Decision record: `DECISIONS.md`, "Week 2 direction".

## How it works
- **Archive:** every ingested transcript also goes into `data_store/archive.db` (SQLite + FTS5). You can import a folder with `archive import`.
- **Tools:** `list_meetings`, `search_meetings`, `read_meeting`, then `submit_report`.
- **Guards:**
  - a step budget with a warning before the end;
  - a repeat guard against identical calls;
  - context compaction (the oldest tool results are elided);
  - a citation guard (each quote must be on the cited line).
- **Prompt injection:** transcript text is data. The demo series has a planted injection line.
- **UI:** an **Ask** tab in the web page shows live steps, a cited report, the surrounding lines on hover, and metrics.

## Results
- **Live demo question:** about 20 s, 3 model calls. It traced both slips (Nov 27 → Dec 4 → Dec 11), ignored the injection, and named load testing as unowned.
- **Real meetings:** `archive backfill` loaded the 26 meetings ingest had already processed. A live question about repeated blockers returned a cited answer in about 30 s.
- **Research evals:** 8/8 on the first run (`evals/results/research/`). This is **in-sample**: the corpus and questions were written together. Treat it as a smoke test.

## Next (Week 2 → 3)
- Retries with backoff on gateway outages; a cost cap per question.
- A LangGraph research engine behind the same interface, compared with the raw engine.
- A held-out corpus, harder questions, runs repeated three times, and a weakened-agent check that the evals can fail.
- An LLM judge for answer quality, checked against 15–20 hand labels.

Related: [[Work-Log]], [[Engineering-3-Week-Playbook]], [[Reminders]].
