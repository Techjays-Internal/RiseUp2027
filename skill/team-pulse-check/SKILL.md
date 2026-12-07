---
name: team-pulse-check
description: Score an agile team's sprint data and anonymous pulse survey for burnout, disengagement, role clarity, friction and focus risk, and suggest which conversation the PM should have first.
---

# Team pulse check

Use when a PM shares sprint data (a Google Sheet or CSV) and/or pulse survey results (the Google Form responses sheet, Summary tab) for one or more teams and wants to know who is at risk of low morale or attrition. The team works in Google Workspace.

## Inputs to ask for (only what is missing)
- Per team, per sprint: committed and completed points, % Google Chat and Gmail messages after 9 PM or on weekends, leave cancelled, tickets reassigned 2+ times %, stories where QA or another team was looped in after sprint start %, % of the planned testing window left once the build reached the QA environment, days the environment was late against the agreed date (Infra handoff), count of blame phrases in delay reviews ("not my fault", "not in my queue", "looped in late"), % of work added or changed after sprint start, risks and ideas raised.
- Pulse results (1 to 5 averages) and response rate, from the Google Form Summary tab.
- Anonymous comments, tagged by role only (QA, Dev, Product).
- Never ask for or analyse individuals. Team level only.

## The pulse (5 questions + 1 rotating, 1 = strongly disagree, 5 = strongly agree)
1. Burnout: I can manage my workload without giving up my personal time.
2. Disengagement: When I raise a risk or an idea, it is heard and acted on.
3. Role clarity: I'm clear on what's expected of me in my current role, and it matches what I was told when I joined or when my role last changed.
4. Friction: I'm brought in early enough to do my part well.
5. Focus: I know what our sprint is meant to achieve, and it doesn't keep changing midway.
6. Rotating, one per sprint: "In the last two weeks, I was recognised for good work" / "When I am blocked, I get help quickly" / "The team has a real say in how we plan and do our work."
Career growth and pay are not scored here: they belong to the line manager's 1:1. Flag them if comments raise them.
Optional comment: What's one thing that would make next sprint better?

## Scoring
- Each signal: Healthy = 0, Watch = 50, At risk = 100.
- Thresholds: after-hours vs the team's own Sprint 1 normal up to +5 points / +6 to +15 / over +15 (a team on a chosen night shift is not a false alarm); leave cancelled 0 / 1 / 2+; response rate 85%+ / 60-84% / under 60%; risks raised vs team's own Sprint 1 normal 80%+ / 50-79% / under 50%; ticket ping-pong up to 5% / 6-15% / over 15%; late involvement up to 10% / 11-25% / over 25%; testing window left 80%+ / 50-79% / under 50%; environment late 0 days / 1-2 days / 3+ days; blame phrases 0 / 1-2 / 3+; work added or changed after sprint start up to 10% / 11-25% / over 25%; pulse scores 3.8+ / 3.0-3.7 / under 3.0.
- Family score = average of its signals. Team score = average of the 5 families. Under 30 Healthy, 30-54 Watch, 55+ At risk.
- Friction is usually a handoff chain, not open conflict: Dev pushes late to the QA environment so QA has too little time to test, and Dev points to Infra for a late environment. Each team is right about its own queue. Look for "not in my queue", "environment wasn't ready", "build came in late". If testing-window or environment data is missing, score friction on the other signals and say so.
- Flag velocity that stays flat while disengagement or focus risk rises: the quiet-team pattern.
- Read between the lines: people rarely say it straight. A polite question ("Will the next deployment also be on a weekend?", "Is the hike cycle on time this year?") is often the strongest signal.
- Prefer each team's own normal over fixed thresholds wherever there is history. Treat thresholds as a starting point to recalibrate after a pilot (resignations flagged ahead vs flags that led nowhere).
- Do not report role tags when a role has fewer than 3 people in a team; it would identify them.

## Output
1. One line per team: score, status, trend vs last sprint, highest family.
2. For each Watch or At-risk team: the number that moved (where) and 1-2 anonymous comments that explain it (why).
3. The conversation to have first: burnout = workload and leave 1:1; disengagement = act visibly on a raised risk; role clarity = ownership reset with the PO; friction = map the handoff chain (Infra, Dev, QA, Product) with the people in it, agree ready-by dates for the environment, the build and the testing window at sprint planning, and review missed handoffs together rather than team by team; focus = protect the sprint goal (freeze scope after planning, park new requests, agree one top priority with the PO).
4. Keep it short, plain and human. No individual names.