---
tags:
  - rise-up-2027
  - standup-copilot
  - research-agent
  - week-2
created: 2026-12-05
updated: 2026-12-05
---

# Pre-Standup Brief

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Builds on [[Research-Agent|Research Agent (Ask)]]

## Why
Peer demos at the Dec 5 Show & Tell showed framework comparisons, evals and traces. This feature is meant to be what sets StandupCopilot apart. Instead of waiting for someone to ask, it tells you **what to raise before the next standup**, with proof for each point.

## What it flags
- **Slipped date:** a target date that moved between meetings.
- **Reversed decision:** a later meeting contradicts an earlier decision.
- **Nobody owns it:** a task mentioned again and again with no owner.
- **Repeat promise:** the same "I'll do it" said over and over.

At most 5 flags, most important first, plus "Ask at the standup" questions.

## How
- It reuses the research agent: the same engine, tools, harness guards and citation guard. The question is fixed (`domain/rules/brief_question.py`).
- `StandupBrief` subclasses `ResearchReport`, and `BriefFlag` subclasses `Finding` and adds `kind`. `ReportValidator` takes the report type as a constructor parameter, so no code branches on report type.
- **Rule in code:** every flag must cite at least 2 different meetings. Peers found the same lesson: a rule left in the prompt gets ignored, the same rule in code holds.
- `PrepareBrief` use case; `brief SLUG --date` CLI; a section in the app.

## Results
- **Demo series (made up):** it caught all 4 planted storylines and ignored the prompt injection. 3 model calls, about 21 s.
- **Real meetings:** it ran cleanly on the busiest real series and produced 2 flags. It took 5 model calls and about 46 s; input tokens are high (about 166k), so this is a cost to watch.

## Next
- A brief eval suite: expected flags per series and date, scored on recall and on false flags.
- Run it on a schedule before each standup and email it, reusing the reminder digest.
- Live nudges during the meeting.
