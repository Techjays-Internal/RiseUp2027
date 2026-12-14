# What to give the kit

The kit takes **one SOW as a Markdown or plain-text file**. Nothing else. It does not read PDFs, Word files, spreadsheets or folders.

## Before you run it

1. **Convert the SOW to text.** Copy it out of Word or PDF into a `.md` file. Keep the clause numbers (2.1, 6.2, A.1): every role and interview question cites them, and the checker rejects a citation to a clause that is not in the file.
2. **Remove what must not leave the building.** Client names, people's names, rates and anything under NDA. Replace them with placeholders. The SOW text is sent to Claude through your Claude Code sign-in.
3. **Keep the parts that carry staffing signals.** Assumptions, client responsibilities, compliance, quality and appendices are where hidden work sits (a data migration in an assumption, an integration in an appendix). Do not trim them.
4. **Check these are in the file:**

| Needed | Why | If missing |
|---|---|---|
| Project start date | Start, interview-by and onboarding dates are counted from it | Extraction fails: add it |
| Phase table with week numbers | FTE is planned per phase | Extraction fails: add it |
| Named stack, hosting and integrations | Scorecards test them | Status becomes NEEDS INPUT and the kit lists questions |
| Effort estimate in person-hours | Budget check | The plan is drawn without a budget check |
| Out-of-scope, later-phase and client-owned items | So they are not staffed | They may be staffed by mistake |

## Template

```markdown
# Statement of Work: <project>

**Project start:** Monday <date>

## 1. Background
1.1 ...

## 2. Scope of services
2.1 **<deliverable>.** <what, and which technology>
2.2 ...

## 3. Phases and milestones
| Phase | Weeks | Dates | Milestone |
|---|---|---|---|
| P1 <name> | 1–2 | ... | M1: ... |

## 4. Team and governance
4.1 ...
4.2 Estimated effort is <N> person-hours, at 40 hours per person-week.

## 5. Client responsibilities
## 6. Assumptions
## 7. Compliance / quality
## 8. Out of scope
## Appendix A: Integration notes
```

## What you get back

In `runs/<sow-name>/`:

| File | What it is |
|---|---|
| `team-sizing-pack.md` | The pack to review: staffing plan, what is not staffed and why, open questions, scorecards, onboarding with dates, rules applied, approval line |
| `facts.json` | What was read from the SOW, each item with its clause and an exact quote |
| `staffing_plan.json` | The computed plan (code, not the model) |
| `pack.json` | Scorecards and onboarding as data |
| `run_log.json` | Every check round, every failure fed back, time and cost per call |

To change how teams are sized (FTE per workstream size, QA ratio, hiring lead time), edit `kit/rules/sizing_rules.json`. Do not ask the model to change numbers.
