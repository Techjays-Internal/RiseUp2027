---
tags:
  - rise-up-2027
  - standup-copilot
  - feature
created: 2026-12-05
updated: 2026-12-07
---

# Projects, Health Score and Today Page

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]]

**Idea:** a personal app. Anyone runs it for themselves, sets their name, and opens one screen in the morning to see which of **their** projects is slipping and why.

## Projects are not meeting series
- **A project** groups its internal standup, client status reviews, demos and test prep.
- **Not a project:** 1:1s, training and general meetings. Their items are listed but get no score.
- **How grouping happens:** one model call suggests a project for each new series, using its title, the opening lines of its latest meeting and a few items. It runs after each fetch. Meeting text is fenced in the prompt as data, never instructions.
- **The user decides:** suggestions stay *suggested* until confirmed in Settings › Projects, and a confirmed choice is never overwritten. Typing the same name merges two series into one project.
- **Storage:** choices live in `data_store/projects.json` (local, gitignored), written atomically. A broken file raises an error instead of silently forgetting the user's choices.

## Mine first
Everyone's items are still recorded and shown, but the user's own come first ("yours" column). Today and the score are about the user's own work.

## The score (your work only)
100 minus capped penalties, computed in code with no model call, over the user's open actions, blockers and risks across all of a project's series.

| Signal | Cost |
|---|---|
| Overdue | 6 each, max 30 |
| Open blocker | 8 each, max 24 |
| Open risk | 3 each, max 12 |
| Stuck (open, not mentioned in 5+ standups of its own series) | 25 × share of open work |

On track at 75 and above, at risk from 50 to 74, off track below 50. Fewer than 3 meetings shows an "early" badge. Other people's open items appear as a count on the card and are not scored.

**Design choices**
- **Every point lost has a visible reason.**
- **Caps** stop one signal from swamping the rest.
- **Shares, not counts,** for stuck, so a big project isn't punished for its size.
- **Stuck is judged per series:** a weekly client review isn't "stuck" because the daily standup met five times.
- **No trend yet:** past "stuck" state can't be rebuilt from the tracker. A trend needs daily snapshots.

## Today page
- Totals: projects, how many need attention, your overdue, due-today and open-blocker counts.
- One card per project, worst first.
- Needs you: your overdue, due-today and next-working-day items.
- Your items from 1:1s and other meetings.
- Blockers nobody owns.
- CLI: `cli today`, `cli projects list|suggest|set`.

## First result on real data
- 8 meeting series became 4 projects plus 1 "not a project" (a bootcamp kickoff).
- The AI correctly grouped a client's biweekly call with its internal catch-up; from the names alone I had guessed those were 1:1s.
- Measured on the user's own items, every project is on track or close (one overdue item). The earlier "off track" scores came from other people's work.

Related: [[Pre-Standup-Brief|Pre-Standup Brief]], [[Work-Log|Work Log]].
