---
name: plays-and-traps
description: Find repeatable winning plays and early failure traps across several project closure records, with record IDs behind every claim, evidence labels and a PM review section. Use when a PM shares closure reports from past projects and asks what worked, what went wrong early, or for lessons for new PMs.
---

# Plays and traps

Turn closure data from several past projects into a short library of **winning plays** and **early failure traps**.

- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

Always write these two terms in full in the output (never just "play" or "trap"), and put the two definitions at the top, because new PMs may not know them. The library is a set of hypotheses for a new PM to check, not proven rules.

**What Claude does:** checks the inputs, tags records, counts evidence, drafts the pattern cards and the matrix.
**What the PM decides:** which items on the checklist to act on, and how, while working through it on their own project.

## Inputs

| Input | Required | Fields |
|---|---|---|
| Closure reports | Yes, at least 2 | One Markdown or text file per project, with a project code and these sections: Summary, Key figures, What went well, What could be improved |
| `projects.csv` | No, adds detail | project_id, project_name, domain, team_size, product_ba_count, dev_count, qa_count, dm_arch_count, client_participants, planned_start, planned_golive, actual_golive, closure_date, planned_budget_k, actual_budget_k, change_requests_logged, uat_defects, prod_defects_escaped, client_csat_5pt |
| `records.csv` | No, adds detail | record_id, project_id, date, phase, forum, speaker_group, record_type, text |

**Two modes.** *Reports-only mode* uses the closure reports alone: this is what most new PMs have. *Full mode* adds `projects.csv` and `records.csv`, which give phases, speaker groups and dated records, so early signals and corroboration can be checked. Say at the top of the output which mode was used. In reports-only mode, every lesson carries the tag **reported, not corroborated** once, in the header, not on each card.

If fewer than 2 closure reports are given, stop and say so. If a field is blank, keep going and list it under "Inputs missing". Never fill a gap with a guess.

## Steps

Use standard phase names: Discovery, Design, Build, Test, UAT, Release, Post Go-Live. If a source uses another name (for example "Hypercare"), map it to the standard one.

1. **Check inputs.** Run `python3 scripts/check_reports.py <reports>`. It flags missing sections and blank figures, and gives every report item a reference ID to cite (for example APL-CR-W1, went well item 1). In full mode also run `python3 scripts/check_inputs.py <projects.csv> <records.csv>`. Copy the findings (blank, malformed or unexpected values, each with its row or record ID) into the review section. The scripts are optional: if code execution or Python is not available (for example when working in a folder on the PM's computer), do the same checks by reading the files and say so in one line. Never ask the PM to install Python.
2. **Compute each project's own baseline.** In reports-only mode take the figures from each report's Key figures table and cite them as `<CODE>-CR-KF`. In full mode run `python3 scripts/baselines.py <projects.csv>`, which reports go-live slip in days, budget variance in thousands and percent, defects and CSAT, each with its source row. Use these figures exactly. Do not round them, and do not compare a project with an industry benchmark except as a sanity check.
3. **Tag records.** Read every report item (and every record, in full mode) and give it one theme, based on its text. Use `record_type` only as a hint: a blank or wrong type is still tagged by its text. Many records hint rather than state, so read for meaning, not keywords.
4. **Group into candidate patterns.** Group themes that describe the same habit or warning sign across projects. Mark each as a **Winning play** (it helped) or an **Early failure trap** (it hurt). When one project shows the trap and another shows its fix, write one card with Type **Winning play and early failure trap** and say which projects show which side.
5. **Label the evidence.** Count distinct projects with at least one supporting record.
   - **Strong:** seen in 3 or more projects.
   - **Emerging:** seen in 2 projects.
   - **Single-project lesson:** seen in 1 project. List these in their own section.
   - Also count distinct speaker groups. Note "one group only" when all records come from one group.
   - Add the tag **reported, not corroborated** to any claim found only in a closure report, with no supporting record. The tag does not change the label.
   - Always show the label in words: "Seen in N of M projects".
6. **Differentiator check.** Using the baselines, find the project with the largest go-live slip and the one with the largest budget variance (percent). If a winning play (any label) also appears in that project, flag it **common practice, not a differentiator**, and say so on its card.
   - Run this check only when 3 or more projects have the figure. With fewer, write "Differentiator check not possible: too few projects".
   - If any project's figure is blank, mark every flag **provisional** and name the project with the blank.
7. **Early signal.** In reports-only mode, phases are usually missing: write "Phase of first signal: unknown (closure report only)" unless the report text names the phase. In full mode, for each early failure trap, give the first record that hinted at it and the record where the damage showed. Call the trap **early** only when that first signal is in the Discovery or Design phase. Otherwise give the phase of the first signal.
8. **Counter-evidence.** List records that contradict a pattern. Never drop them.
9. **Closure report check (full mode only).** Where a closure report says something the records contradict or do not mention, note it under "Conflicts", citing the report line and the record IDs.

## Accuracy rules

- Every figure cites its source row (for example `projects.csv row JUR`) and every quote cites its record ID or closure report reference (for example APL-CR-W1).
- Quotes are copied word for word from the `text` field, inside double quotes, followed by the record ID or report reference in brackets: "quote" (ABC-R-001) or "quote" (ABC-CR-W1). A shortened quote uses an exact part of the text, with no edits.
- Give exact figures or a range (for example "27 to 28"). Never write a rounded or "steady" value.
- Anything not in the data is marked **context** or **unknown**.
- Dates that are blank or not in YYYY-MM-DD are reported as found, not corrected.

## Privacy rules

- Report at group level only. Never name or guess a person, even when a record hints at one ("the ops lead", "the old system's admin").
- Within one project, report only "Internal team" and "Client". Report the role groups (Product & BA, Dev, QA, Delivery Manager/Architect) only pooled across all projects, and only if the pooled group has 3 or more people. A role held by fewer than 3 people in a project is not named for that project.
- If a role group has fewer than 3 people even when pooled (check_inputs.py lists these), count it but do not name it: write "1 further group, not named (under 3 people)".
- Pattern names use plain, neutral words. Leave sensitive words (for example blame, burnout, failure of a person) out of titles.

## Output

Show the dashboard in the chat first, as an artifact (see Dashboard). Above it, write no more than 3 lines:

1. What the lessons are based on, in plain words (for example "Based on the 4 closure reports. Blank figures: TOY CSAT."). In reports-only mode, never describe `projects.csv` or `records.csv` as missing or as an error, even when the reports mention them: they are optional. Do not mention folders or file paths.
2. What was found (for example "5 Strong, 1 Emerging, 2 Single-project lessons").
3. "Your checklists are attached (first two weeks, and all lessons by phase): download them and open them in Google Docs. Open **Why** for the evidence."

Do not repeat the lessons in the chat. Save the full report (baselines, evidence matrix, pattern cards, conflicts and the review section) as `plays_and_traps_report.md`, using `references/output_template.md`, and offer it as a download in one line.

Keep each card short: a reader should take in one card in under a minute.

## Dashboard

1. Write `patterns.json` in the format at the top of `scripts/build_dashboard.py`. Only the required fields are needed. Copy quotes and IDs unchanged.
2. Run `python3 scripts/build_dashboard.py patterns.json dashboard.html --title "<title>" --source "<data used>"`. If code execution is not available, copy `references/dashboard_template.html` and replace `/*DATA*/null` with the JSON yourself.
3. Re-read the JSON you inserted and check it is valid. Show `dashboard.html` as an artifact.
4. If the dashboard cannot be shown, give the plan for the earliest phase as a short list in the chat instead (name, check, one quote with its reference).

## Checklist files

Attach two files next to the dashboard, so the PM can download them in one click and open them in Google Docs or Word. First, `first_two_weeks_checklist.docx`:

1. A title at the top, also set as the document's title: "Start strong: your first two weeks" for the first file, and "Deliver with confidence: what to do and what to watch for in every phase" for the second.
2. One section per phase that has lessons, in this order: Discovery, Design, Build, Test, UAT, Release, Post Go-Live.
3. Each section starts with the heading "<phase> phase" and the line "Do these winning plays. Watch for these early failure traps." Then "Do these: winning plays" and "Watch for these: early failure traps", each with the same items the dashboard shows for that phase, one line per item: a tick box (☐) and its name. Nothing else: no checks, quotes, labels or source line. The evidence stays in the dashboard.
4. Second, `all_lessons_checklist.docx`: the same format, but each section lists every lesson for that phase (a lesson that is both a winning play and an early failure trap goes under winning plays).
5. If a Word file cannot be made, attach `.md` files with the same content.

If the PM asks for the checklist as a Google Doc instead, create one with the same content.
