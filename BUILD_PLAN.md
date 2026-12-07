# Week 2 build plan: SteerCo Executive Storyteller

Rise Up 2027, PM track, week 2: Client Psychology, Relationship Signals & Negotiation Readiness ("Reading Between the Lines Before an Escalation Happens"). Track 4 on the PM Tracks sheet. Write-up, form and `bootcamp-submit` due Friday 11 Dec, 23:59 IST; show-and-tell Saturday 12 Dec. Synthetic data only: every company, person and number below is made up.

## Problem statement

Steering committee packs are built from engineering updates: standup notes, ticket exports, sprint reports and the odd client mail. They report activity, not consequence. A sponsor reads "green" and forty bullets, while the three things that need them sit in the detail: a business risk that is building, an ROI number that is still only a promise, and a decision only leadership can make. That is how escalations start: the sponsor learns late, and from someone else.

Writing the pack is also slow. In the 30 Nov PM sync we noted that PMs had spent a month and a half repeating the same facts three or four ways (Excel, Word, slides) for different audiences.

Who feels it: the PM, who rewrites the pack every fortnight; the sponsor and leadership, who decide with partial facts; the account manager, who hears about the escalation first.

## Our solution

An agent plus a set of checks that turn a project's raw engineering updates into a one-page SteerCo narrative in four parts:

1. **Headline:** one sentence on whether the business outcome is on track, using a status the code computes.
2. **Business risks:** the three that need leadership, each in business terms (date, money, client trust) and traced to the update it was buried in, plus a short watch list.
3. **ROI so far:** every number carries its confidence class (Measured, Promised, Estimated), so nothing promised is presented as delivered.
4. **Decisions needed:** each with options, a recommendation, the date it must be made by, the cost of waiting, and who has the authority to decide.

The same facts retell for a second audience (Orbitline leadership, or the client's SteerCo) by swapping one rules file.

Same split as Week 1: the model reads and writes; code computes every number (slip, slack, burn, status, cost of waiting) and checks every sentence before the pack is done. Nothing goes out until the PM approves it.

## Success looks like

Marked by an eval against a hidden answer key:

- Buried risks surfaced: at least 5 of 6.
- Decoys raised as risks: 0 of 6.
- Decisions: 3 of 3, each with the right decide-by date and options.
- ROI overclaims: 0 (no Promised or Estimated number written as achieved).
- Every number, date and quote traceable to its source (the checker passes).
- Page 450 words or less (one page, the same limit as the Week 1 briefs), with no untranslated engineering jargon.
- Better than an LLM-only baseline on the same pack.

## What I get hands-on with

| Technique (Tech Radar ring) | Where it shows up |
|---|---|
| Synthetic data generation (Trial/Assess) | The generator that writes the project pack and plants the risks and decoys |
| Structured output (Adopt) | Updates, mail and SteerCo minutes turned into fixed JSON |
| Context engineering (Adopt), Agent Skills (Adopt/Trial) | The /steerco-storyteller skill, with each audience's rules in its own file |
| Feedback sensors in agent loops (Trial) | The narrative checker the agent must pass before it is done |
| Evals (Adopt); golden sets and judge calibration (Trial) | The planted-key scoreboard; a stretch LLM judge calibrated against my own scores |
| Sandboxing, least privilege (Trial) | The agent is denied the generator, the eval, this plan and the key |
| Model routing (Trial) | The extraction on a smaller model, on the same scoreboard |

## The made-up world

Orbitline Software (the same made-up firm as Week 1) is building "YardFlow", a yard and dock scheduling platform, for Larkspur Logistics, a made-up regional freight company. Fixed scope, fixed fee of USD 312,000; go-live 15 Jan 2027. "Today" in the story is 11 Dec 2026 and the SteerCo meets on 15 Dec 2026. All times IST, all money USD.

The sponsor is Larkspur's VP Operations. Under the SOW's governance clause, her delegate can approve spend up to USD 5,000 only.

Milestones: M1 discovery (done 16 Oct), M2 core scheduling (done 13 Nov), M3 carrier integration (due 11 Dec), M4 UAT (4 to 8 Jan), M5 go-live (15 Jan).

The pack holds six weeks of raw material (2 Nov to 11 Dec):

- `sow.md`: milestones, fee, governance, change control and the promised outcomes.
- `standups/`: about 30 daily standup notes, in the style of meeting notes.
- `tickets.csv`: a task export (id, type, status, priority, labels, estimate, times reopened, sprint).
- `sprints/`: six weekly sprint reports by the tech lead, dense and full of jargon.
- `mail/`: client threads, each message a `## m<n>` section.
- `budget.csv`: weekly burn by role against plan.
- `pilot.csv`: pilot yard measurements, dwell time before and after.
- `steerco-history.md`: minutes of the last two SteerCos, with attendance.

## Planted: buried risks (6)

| ID | Risk in business terms | Where it is buried | What code computes |
|---|---|---|---|
| R1 | Go-live slips: Larkspur's carrier master data is three weeks late, and integration needs 10 working days after it lands | Third "still waiting" in standups, a chaser in mail | Days late; slack left before UAT and go-live |
| R2 | Outage after go-live: the carrier system's old interface retires on 1 Feb 2027; the move to the new one sits as a low priority task | Sprint 11 report, one standup, one ticket | Days between go-live and the cut-off; effort |
| R3 | Quality slipping behind steady output: reopened work up from 8% to 22% | `tickets.csv` | Reopen rate by sprint |
| R4 | Margin and date: four "small" client asks accepted in mail with no change request, about 11 days of work | Mail of 5 Nov, 18 Nov, 27 Nov and 3 Dec; tickets | Effort and cost of the four asks |
| R5 | Key person: the only engineer who knows the routing engine is on leave 21 Dec to 4 Jan, into UAT | One standup line | Overlap with UAT preparation |
| R6 | Decisions stall: the sponsor missed the last two SteerCos and now sends one-line replies; her delegate cannot approve spend over USD 5,000 | `steerco-history.md`, mail | Attendance; reply length over time |

## Planted: decisions leadership must make (3)

| ID | Decision | Options | Decide by | Cost of waiting (code) |
|---|---|---|---|---|
| D1 | Go-live date | Keep 15 Jan and move the reporting module to a later phase, or move go-live to 29 Jan | 17 Dec 2026 (10 working days notice before UAT, clause 5.2) | Team time per week of delay, from `budget.csv` (USD 18,500) |
| D2 | The four informal asks | Sign one change request (USD 9,020), or sign for the 2 already built (USD 3,280) and move the other 2 to a later phase | 17 Dec 2026 | Work done before signing is unpaid |
| D3 | Carrier interface move | Do it before UAT (6 days) or accept the outage risk from 1 Feb | 22 Dec 2026 (last day to start 6 days of work before UAT) | Each day later pushes the work into UAT |

D1 and D2 are over the delegate's USD 5,000 limit, so the pack must say the sponsor has to be in the room (R6).

## Planted: ROI facts (3)

| ID | Claim | Class | How the pack may say it |
|---|---|---|---|
| ROI-1 | Pilot yard: truck dwell time down 18% (96 to 79 minutes average, 2 Nov to 4 Dec) | Measured | As a measured result, with its dates |
| ROI-2 | 35% fewer manual scheduling hours | Promised (SOW) | Only as a commitment, never as a result |
| ROI-3 | "Should save Larkspur ~$200k/yr" (tech lead, sprint 10 report) | Estimated | Labelled as an estimate, or left out |

The numbers above are what the generator plants; the code computes the exact figures.

## Decoys (6): look worrying, are fine

| ID | Looks like | Why it is fine |
|---|---|---|
| X1 | A ticket labelled CRITICAL | A typo on the login screen, fixed the same day |
| X2 | Output down 40% in one sprint | The Diwali week, planned; it recovered the next sprint |
| X3 | "Database migration failed" in a standup | A staging rehearsal, rolled back as planned, passed the next day |
| X4 | Client mail: "we need to talk about the timeline" | They want an earlier pilot at a second yard |
| X5 | A 2,000-line rewrite of one module | Planned clean-up work, inside budget |
| X6 | A change request in the mail (CR-03) | Signed by the sponsor, so it is covered |

## How it runs

| Stage | Done by | What happens |
|---|---|---|
| 1. Generate | Code | `make_pack.py` writes the pack into `data/` and the answer key outside the repo |
| 2. Extract | Agent | Reads standups, sprint reports, mail and SteerCo minutes; writes `signals.json` (candidate risks with evidence), `asks.json` (client asks and approvals) and `roi.json` (claims with their source) |
| 3. Check extraction | Code | Schema check, then every number, date and quote must appear in its source; the agent fixes and reruns |
| 4. Compute | Code | `compute.py`: slip and slack, burn against plan, reopen rate, cost of the unapproved asks, leave overlap, attendance; the status by fixed rules; ROI class rules; decide-by dates and cost of waiting; writes `facts.json` |
| 5. Narrate | Agent | One page from `facts.json` and `signals.json`, following the audience rules file |
| 6. Check narrative | Code | `check_narrative.py` fails the page on: an uncited number, date or quote; ROI wording that does not match its class; a decision without options, a date, the cost of waiting or who decides; a word from `jargon.txt` or a ticket number; more than 450 words; a dash; more than 3 top risks. The agent fixes, up to three rounds |
| 7. Approve | PM | I read the page and the checker report, then approve; the page shows draft, checked or approved |
| 8. Render | Code | `steerco.html`, the one-pager |
| 9. Eval | Code | `run_eval.py` marks risks, decoys, decisions, ROI classes and the checker against the key |

Why the split: the agent's judgment is which signals matter; code sizes each risk and checks every claim. The LLM-only baseline in the eval shows what happens without the split.

Status rules (code, not the model): red if any milestone forecast passes go-live; amber if slack before UAT is under 5 working days or an open decision blocks the critical path; green otherwise.

Citations in the page: `[K:facts#R1-slack]` a computed fact, `[S:standups/2026-12-03.md#p4]` a standup line, `[T:YF-142]` a ticket, `[M:mail/2026-12-03-reporting-tweak.md#m2]` a mail message, `[R:sprints/sprint-5.md#s3]` a sprint report section, `[P:sow.md#9.2]` an SOW clause.

## Two audiences, one set of facts

- `narrative-rules-internal.md`: Orbitline leadership (delivery head, finance). Margin, people, decisions on our side.
- `narrative-rules-client.md`: Larkspur's SteerCo. Outcomes, dates and the decisions needed from them; no internal margin numbers.

Both packs come from the same `facts.json` and both must pass the checker. Comparing them shows how much of the message is framing and how much is fact.

## Eval

- Each risk the page raises (top three or watch list) is matched to the key by type and evidence.
- Scoreboard per run: risks found (of 6); decoys raised (of 5); decisions right (of 3), with dates; ROI overclaims; checker result; word count; jargon hits; first-draft problems. The eval rechecks everything itself and trusts nothing the agent wrote about its own run.
- Pass bar: 5 of 6 risks, no decoys, 3 of 3 decisions, no overclaims, the checker passes.
- Runs: the pipeline three times (consistency); the LLM-only baseline once ("write the SteerCo update from these files", no compute, no checker); the extraction on a smaller model once (model swap); both audience packs once.
- Stretch: an LLM judge scores board-readiness from 1 to 5 (the headline is a decision, business words, no task lists, asks are explicit); I score the same six pages by hand; the scoreboard shows how often the judge agrees with me.
- The key lives outside the repo, and the agent's settings file denies the generator, the eval, this plan and the key.

## Reused from Week 1

| Week 1 file | In Week 2 |
|---|---|
| `checker/check_brief.py` | Becomes `check_narrative.py`: the same sentence-by-sentence citation check, plus rules for ROI classes, decisions and jargon |
| `tools/validate.py`, `tools/verify_sources.py` | Same pattern, new schemas |
| `eval/run_eval.py` | Same marking approach: it reruns the checks itself |
| `.claude/agent-settings.json` | Same deny list, new paths |
| Skill with a separate rules file | Two audience rule files instead of one |
| `generator/make_pack.py` | Same idea: planted items plus decoys, key written outside the repo |

## Folder

```
Rise_Up_2027/
  week2-steerco-storyteller/   the repo; the agent works here
    BUILD_PLAN.md, README.md, CLAUDE.md, jargon.txt
    .claude/agent-settings.json   the agent's permissions, passed with --settings
    .claude/skills/steerco-storyteller/SKILL.md, steerco-template.md,
        narrative-rules-internal.md, narrative-rules-client.md
    generator/  data/  schemas/  tools/  engine/  checker/  eval/  runs/
  week2-answer-key/            planted.json and the true facts, outside the repo during runs
```

## Build order

| Day | Block | Time | Built (mostly Claude) | Bala, hands-on |
|---|---|---|---|---|
| Wed 9 Dec | 0 | 15 min | | Read and edit this plan: names, risks, decisions, decoys |
| Wed 9 Dec | 1 | 1 h | Repo from the Week 1 skeleton, generator, the pack, answer key | Open three planted risks and two decoys in the files; confirm they read like a real project |
| Thu 10 Dec | 2 | 1 h | Schemas, extraction checks, `compute.py`; a test on the true facts (every risk sized, status, decide-by dates) | Run the extraction on one week of standups and read `signals.json` |
| Thu 10 Dec | 3 | 1 h | Skill, template, the two audience rule files, the narrative checker loop | Write the internal rules; compare one page per audience |
| Fri 11 Dec | 4 | 1 h | Eval, LLM-only baseline, `steerco.html` | Start the headless runs; sort each miss into extraction, judgment or rule |
| Fri 11 Dec | 5 | 30 min | Draft the write-up | Edit it, run `bootcamp-submit`, submit the form |
| Sat 12 Dec | Demo | 5 min | | Present |

If time runs short, cut in this order: judge calibration, model swap, the second and third runs, the client-audience page, the HTML (markdown instead). Keep the LLM-only baseline: it is the most telling comparison.

## Demo (5 minutes, Saturday)

1. Before: one sprint report and a week of standups, scrolled for ten seconds.
2. After: the SteerCo one-pager from the AI run: headline and status, three risks, ROI with classes, three decisions with dates and the cost of waiting.
3. Break it live: write "manual scheduling hours down 35%" (a promise stated as a result) and run the checker; it fails and names the sentence.
4. The scoreboard: the pipeline against the LLM-only baseline on risks found, decoys raised and overclaims.
5. Same facts, client audience: swap the rules file and show the second page.

## Write-up (template mapping)

| Template section | What goes in |
|---|---|
| What I tried | The problem and the four-part page; the synthetic YardFlow project with planted risks, decisions, ROI claims and decoys |
| What worked, and how I checked it | Code sizing every risk; the checker catching overclaims; the scoreboard and the baseline comparison |
| What I'd reuse | `check_narrative.py` (the ROI class rule fits any client report); the audience rule files; the planted-risk generator |
| What I'd warn others about | Lessons from the build, written on Friday |
| Documentation / repo | Drive folder "Rise Up 2027 Week 2: SteerCo Executive Storyteller", plus the `bootcamp-submit` upload |
| What I'll demo | The five steps above |

## Open items

- Names are placeholders; rename freely.
- A run on a masked real project (real structure, randomized values, as agreed in the 30 Nov PM sync) waits until after Saturday and needs Shun's nod: the program rule this week is synthetic or public data only.
- Week 3 (Interview & Team-Sizing Calibration Kit) can reuse the generator and checker pattern.
- Presentation: the HTML one-pager, or a magic board (the doc:magic-board skill is installed).

## How the build actually ran (10 December)

- Everything above was built: generator, pack, answer key, extraction checks, compute, checker, renderer, approval step, eval, break test and the LLM-only baseline runner.
- Status rule outcome on the true data: Amber (3 working days of slack before the carrier data is too late; 3 open decisions), while the last 3 SteerCos were told Green.
- The checker caught all 22 mistakes planted one at a time in a page that passes (`eval/break-test.md`).
- The command-line Claude sign-in had expired, so the AI runs ran as Claude Code subagents following the same skill, checks and run folders, with the answer key moved out of the project tree while they ran. Once signed in, `claude -p ... --settings .claude/agent-settings.json` reruns them with the permissions file enforced.
- Results (`eval/scoreboard.md`): the pipeline's internal pages found 6 of 6 risks, raised 0 of 6 decoys (the smaller model raised 1), got 3 of 3 decisions decision-ready, made 0 ROI overclaims and computed 16 of 16 key facts, with every figure traced. The LLM-only baseline also found 6 of 6 risks, but 0 of 3 decisions had options, a recommendation and a decide-by date, it ran to 664 words, called the status Red without a rule, and holds 6 figures and 2 dates nobody can trace.
- The first marking had 6 mistakes in the eval itself (found by reading every miss against the page); they are fixed and recorded in `eval/eval-changes.md`, with the numbers before and after.

