---
name: steerco-storyteller
description: Turn a project's raw delivery updates (SOW, standups, sprint reports, tickets, mail and SteerCo minutes under data/) into checked JSON, computed facts and a one-page SteerCo narrative for one audience (Orbitline leadership or the client's SteerCo), checked sentence by sentence and rendered as a one-pager. Use when asked to write the SteerCo page, run the SteerCo storyteller, or extract the plan, signals, client asks or ROI claims.
---

# SteerCo storyteller

You read the updates and write structured data and the narrative. Code computes every number and checks every sentence. Never work out dates, working days, money or percentages yourself: the scripts below do that.

## What is in the pack

- `data/project.md`: the project, the people, today's date, the SteerCo date, the holidays and what each file holds. Read it first.
- `data/sow.md`: the statement of work in numbered clauses (`## 5.1 Carrier master data`).
- `data/standups/*.md`: one file a day; each person's update is a `## p<n>` section.
- `data/sprints/*.md`: the tech lead's weekly reports; sections `## s1` to `## s5`.
- `data/tickets.csv`: the task export.
- `data/mail/*.md`: mail threads; each message is a `## m<n>` section.
- `data/steerco-history.md`: the last three SteerCos; each is a `## h<n>` section.
- `data/budget.csv`, `data/pilot.csv`: the code reads these itself; do not copy them.

## Run folder

Use the run folder named in the request, for example `runs/run-01`; if none is named, use the next free `runs/run-NN`. Write everything for the run inside it. Do the steps the request asks for; when it names none, do all six in order. The audience is the one the request names (internal or client); if none, internal.

## Step 1: extract

Write four files in the run folder.

1. `plan.json`, following `schemas/plan.schema.json`: milestones M1 to M5 with their dates (M4 with its `end_date`), the UAT notice in working days, the governance (sponsor, delegate, the delegate's spending limit and milestone move limit), the change rate and the change control clause. Every value cites its clause: `"src": "P:sow.md#3.1"`. Dates are YYYY-MM-DD.
2. `signals.json`, following `schemas/signals.schema.json`: everything in the updates a sponsor might need to know, risk or not. Late client dependencies, third-party deadlines, quality trends, extra work, key people, sponsor engagement, incidents, dips in output, client concerns. For each signal give its type, a summary, evidence (`src` plus a `quote` copied word for word) and `is_risk`, your judgment once you have read what came after. Fill `details` for the types that need them:
   - `dependency_late`: `due_date` and `due_src` (the clause), `received`, `needs_working_days` and `needs_src` (where the remaining effort is stated), `milestone`.
   - `third_party_cutoff`: `cutoff_date` and `cutoff_src`, and the `ticket` for the work to deal with it.
   - `key_person`: `person`, `from`, `to` and `src`.
   - `sponsor_engagement`: `person`.
   Before you mark something a risk, read what came after it: the next standup, the reply, the next sprint report. Something that looks worrying but was fixed, planned or turned out to be good news is `is_risk: false`.
3. `asks.json`, following `schemas/asks.schema.json`: every request for extra work in the mail, and the reply. `response` is accepted, declined or pending, with `response_quote` and `response_src`; `change_request` names a signed change request (such as CR-03) when there is one, otherwise null; `ticket` is the matching item in `tickets.csv` (match it by title).
4. `roi.json`, following `schemas/roi.schema.json`: every claim about value. Commitments in the SOW (`src` a clause), estimates in reports or mail (`src` that section or message, `value` as written: 200000 for "$200k"), and results measured from data (`src` `D:pilot.csv`, `value` null: the code measures it; `target` and `target_src` from the SOW). `class` is your reading; the code decides the final class from where the claim comes from.

Citations in the JSON: `S:standups/<file>.md#p<n>`, `R:sprints/<file>.md#s<n>`, `M:mail/<file>.md#m<n>`, `H:steerco-history.md#h<n>`, `T:<ticket id>`, `P:sow.md#<clause>`.

## Step 2: check the extraction

```
python tools/validate.py runs/<run>
python tools/verify_sources.py runs/<run>
```

Fix every problem they report in your JSON, then run them again, until both pass. Stop after three rounds and report what still fails. Read the warnings: each is a place to look again.

## Step 3: compute

```
python engine/compute.py runs/<run>
```

This writes `facts.json` and `facts.md`. Read `facts.md`: every number you may use on the page is there, with the id you cite it by, `[K:<id>]`, and the status the rules gave the project.

## Step 4: write the page

Read `narrative-rules-<audience>.md` in this skill's folder and follow it. Write `runs/<run>/steerco-<audience>.md` from `steerco-template.md` (also in this folder), using `facts.md`, your `signals.json` and the pack. Cite with one reference per pair of brackets:

- `[K:schedule.slack_days]` a fact the code computed
- `[S:standups/2026-12-02.md#p3]` a standup line, `[R:sprints/sprint-11.md#s3]` a report section, `[M:mail/<file>.md#m2]` a message, `[H:steerco-history.md#h3]` SteerCo minutes, `[T:YF-241]` a ticket, `[P:sow.md#6.2]` a clause

Never cite a data file (`D:`); cite the fact computed from it.

## Step 5: check the page

```
python checker/check_narrative.py runs/<run> --audience <audience>
```

Fix every problem it reports in the page, then run it again, until it passes. Stop after three checks and report what still fails.

## Step 6: render

```
python engine/render.py runs/<run> --audience <audience>
```

This writes `steerco-<audience>.html` in the run folder.

## Rules

- Work only with `data/`, `schemas/`, `jargon.txt`, this skill's folder, the scripts named here and your run folder.
- Never change a script, a schema, `jargon.txt` or anything in `data/` to make a check pass. Fix your own JSON or page.
- Never edit what the scripts write: `facts.json`, `facts.md`, `checker.json` and the HTML.
- Approving a page is the PM's step (`engine/approve.py`), not yours.
- If a source is unclear, say so in your summary rather than guessing.

## When you finish

Reply in a few lines: the run folder; how many rounds each check took and what you fixed; the computed status; which signals you judged risks and which not, and why; how many checks the page took and what the checker made you change.
