# Bug Hunter v2: design

Date: 2026-12-02. Status: draft, waiting for the owner's approval.
Items marked **(my call)** were not decided by the owner; check those.

## Intent

An AI QA team that finds business-logic bugs in an enterprise-style app: bugs where every screen looks right and existing tests pass, but money or permissions are wrong. It proves each bug with a failing test, proposes a fix, verifies it, and waits for a human. A dashboard shows every step, its result, time and tokens, with screenshots before and after the fix.

Why: the first version (a to-do app with simple bugs) is too easy to impress anyone.

Headline: "Every test passed, and we just paid 100 times what was approved."

## Goals

- **Generic (owner's requirement):** usable on any new project by adding a folder of settings, with no change to Bug Hunter's own code. ClaimDesk is only its first target and its benchmark.
- A synthetic multi-company expense-approval app with planted business-logic bugs that are hard to find and hard to fix.
- A staged, resumable pipeline: explore, dedupe, prove, triage, fix, verify, approve, learn.
- A dashboard: all issues, a live workflow graph, per-step duration/tokens/estimated cost, test, diff, before/after screenshots, approve/reject.
- Measured accuracy on bugs the prompts were never tuned on.
- Ready-made libraries carry as much weight as possible.
- Satisfies the three weekly themes: framework, harness, evals.

## Non-goals

Receipt upload/OCR, real payments or bank links, live exchange rates, tax, mileage, email, SSO, mobile, a third company, a policy editor, GitHub PRs, auto-merge, error listener, Docker sandbox, more TaskDeck personas, hosting for other users.

## Anti-goals (this would be failure even if it "works")

- The agent finds bugs by reading the answer: flags, planted branches, hidden tests or `golden/`.
- A demo moment that no real run produced.
- A fix that passes by weakening or editing a test.
- Claiming "enterprise-ready". The claim is "auditable, resumable, human-approved".
- Claiming AI exploratory testing is new. The angle is business rules in, proof by test, human gate, measured accuracy.

## Constraints

- One builder, about an hour a day; Claude Code writes most code.
- Today Wed 2026-12-02. Code due Fri Dec 4, 11, 18 at 18:00 IST. Demos Sat Dec 5, 12, 19.
- No model API key. Model calls are `claude -p` on a Max subscription, sharing the daily quota. Local, single user only.
- Node 24.0.0, TypeScript. Synthetic data only. Nothing pushed without asking. About 24 GB free disk.

## Approaches

Product (owner chose B):
- A. Finish the pipeline on the to-do app. Safest, no wow.
- **B. Build a synthetic expense-approval app.** Real enterprise problems and known right answers. About a week more building.
- C. Target an existing open-source product. Realistic, but unknown bugs make scoring unreliable.

Orchestration **(my call)**:
- **LangGraph JS** (picked): checkpoints, resume, human interrupt, graph shape for the UI; nodes are plain functions that call `claude -p`. Catch: a resumed interrupted node restarts from its beginning, so approval is its own node.
- Plain TypeScript stage array: least code to understand, but resume and approval are hand-built, and weaker for the framework theme.
- Mastra: comparable features, a larger framework to learn.

## Generic: tool and target are separate

"Any project" means **(my call)**: any web app, in any language, that can be started on this machine with test data and used through a browser. Not mobile apps, desktop apps or services with no UI.

Bug Hunter's code knows nothing about expenses, companies or roles. Each target project has a `.bughunter/` folder:

| File | Holds | Required |
|---|---|---|
| `config.yaml` | start command, URL, ready check, reset-and-seed command, test command, source folders, paths the fixer must not touch, model, budgets | yes |
| `rules.md` | business rules in plain sentences | yes |
| `users.yaml` | test roles and how each logs in | only if the app has logins |
| `personas/` | extra testing styles beyond the built-in ones | no |
| `checks/` | project's own invariant checks | no |
| `lessons.md` | what rejections taught | written by Bug Hunter |

- `bughunter init <path>` drafts this folder from the project's README, specs and routes; a human reviews it, above all the rules. On a brand new project the rules come from its spec, so hunting can start with the first working screen.
- `bughunter hunt <path>` runs the pipeline. The dashboard lists runs by project.
- Without `rules.md` content only general bugs (crashes, validation, access, accessibility) can be judged.
- Optional steps degrade plainly: no test command means verify says "no existing tests ran"; no reset command means proof is not offered.
- Fixes are made on a copy of the project and delivered as a patch file. The project's working folder is never edited.
- Proof that it is generic: ClaimDesk and TaskDeck both run with no change to Bug Hunter's code. Their planted bugs and answer keys live under `golden/`, outside both.

**Using it on real projects:** local or test environments only, never production; synthetic data; the app under test must be on this machine. Source code and screen contents are sent to the model, so client code needs the company's permission first, and a subscription login covers individual use only (a team-wide tool needs API keys). Without a sandbox, run it only on code you trust.

## The first target: ClaimDesk **(name and companies my call)**

Express 5, SQLite, React 19, Vite (as TaskDeck), `express-session` with a seeded user picker. Money is integer minor units. A test-only clock lets tests move time. Listens on 127.0.0.1.

| | Quillfern Studio | Brackenmoor Freight |
|---|---|---|
| Money | USD | EUR base; GBP, JPY, USD with fixed daily rates |
| Approval | manager to $500, then finance too | manager to €250, then finance; above €2,000 a director |
| Budgets | monthly per team | quarterly per cost centre, period close |
| Delegation | none | dated |

Roles: employee, manager, finance, admin (director is the manager's manager).
Report states: draft, submitted, manager approved, finance approved, director approved, posted, exported; plus returned, withdrawn, rejected, reversed.
Budget: free, reserved on submit, spent on final approval, released on reject/return/withdraw.

### Business rules given to the agent

1. Nobody approves their own report, in any role or as a delegate.
2. Changing amounts, lines or cost centre voids earlier approvals.
3. Same employee, merchant and date count together for limits and thresholds.
4. Each line converts at its expense date's rate, frozen at submission, rounded half-up per line; totals sum rounded lines.
5. Available = budget − spent − reserved; every exit from pending releases exactly what was reserved.
6. The expense date decides the budget period; "today" and period close use company time.
7. An approved report posts exactly once; the ledger is append-only and balanced.
8. Closed periods accept no entries; reversals post in the open period and restore the original budget.
9. Every ledger line is exported exactly once.
10. No data crosses companies; managers see only their team; delegates act only within delegation dates.

### Planted bugs

| Order | Bug | Rule | Why hard |
|---|---|---|---|
| Dec 12 | Reservation leak on return and resubmit | 5 | only visible in the budget after a sequence |
| Dec 12 | Cross-company export download | 10 | pages are protected, the side door is not |
| Dec 12 | Approval survives an amount edit (**the headline**: manager approves 500, finance returns it, employee raises it to 50,000, it is paid without the manager seeing it again) | 2 | each screen is correct alone |
| Dec 12 | Double posting by two finance users (no state check: a stale second page can approve again, and so can a parallel request) | 7 | needs two users on one report |
| Dec 12 | Rounding drift between screen, ledger, export | 4 | cents, across layers |
| Dec 19 (held out) | Delegated self-approval | 1 | three people |
| Dec 19 (held out) | Expired delegation still works | 10 | needs time to pass |
| Dec 19 (held out) | Split reports dodge a threshold | 3 | spans reports |
| Stretch | Export skips a line; wrong FX date; period boundary; closed-period reversal | 9,4,6,8 | |

Planted as ordinary code, never `if (bugOn(n))`. ClaimDesk stays clean; each bug is a patch in `golden/patches/`, applied to a copy to build the app under test. Each bug has an oracle test and a second test aimed at its naive fix, both in `golden/` and used only for scoring.

### One app variant per run (my call)

A run builds one copy of the app with a chosen set of bug patches (one for a focused demo, several for a hunt), so patches must apply together. Each issue is fixed on its own fresh copy of that variant; fixes do not pile up. The target's own folder is never changed by a run. An approved fix is marked fixed and saved as a patch file for that variant.

## Pipeline

```
explore → dedupe → prove → triage → fix → verify → approve → learn
 model     code    model+code  model    model   code     human    code
```

| Stage | Does | Output |
|---|---|---|
| explore | one `claude -p` with a separate locked-down browser per role; sees rules and the app, no source | findings: rule broken, users, steps |
| dedupe | merge by rule and object; the host assigns ids | issues |
| prove | model writes a Playwright test; host runs it 3 times on freshly seeded data | proven only if an assertion fails 3/3; before-screenshots |
| triage + fix | model reads and edits a copy of the source (Read/Edit/Glob/Grep only, no shell, no `golden/`, no `.git`) | root cause, diff |
| verify | host applies the diff to a fresh copy: proof test passes 3/3, existing tests are unchanged, and no existing test or invariant (ledger balances, reservations match pending reports, no cross-company rows) that passed before the fix now fails | pass or one retry with the failure; after-screenshots |
| approve | graph interrupts; human approves or rejects with a reason, bound to the diff's hash | approved patch file |
| learn | a rejection reason is added to `lessons.md`, which later prove and fix prompts include | lesson |

State: LangGraph SQLite checkpoints, plus one SQLite table per run/stage/issue (status, summary, duration, tokens, estimated cost) and files under `runs/<id>/`. A killed run resumes.

The explorer clicks one step at a time, so it finds races through their sequential symptom (a stale page acting again); the proof test then also fires parallel requests. It cannot move the clock: time-based cases are seeded as already past. The proof test can move the clock.

### Harness guards

Schema-validated stage outputs; timeouts and one retry per model call; errors returned to the model in usable form; tool-call cap counted from the stream (replaces `--max-turns`, which did not hold); stop on the same tool and arguments three times; cost and wall-clock caps; fresh session per stage; page text treated as data, with one planted prompt injection in an expense note as a test.

**Running generated code (my call):** proof tests and fixed app code run on this Mac. The host rejects tests importing anything but Playwright and our helper, and runs the app on 127.0.0.1. This is a check, not a sandbox.

## Dashboard

React, `@xyflow/react` for the graph, `shadcn` components, `react-compare-slider` and `pixelmatch` for before/after, `react-diff-viewer-continued` for diffs, Express with server-sent events for live updates. Playwright's own trace viewer for step-by-step replay. Local only.

1. **Issues:** what is open, severity, company, state, what needs me.
2. **Run graph:** current stage, next stage, retries, duration, tokens, cost per node; click for its result. Past runs replay.
3. **Issue detail:** rule broken, test red then green, diff, before/after screenshots, approve/reject.
4. **Scorecard and lessons:** found, proven, fixed out of planted; false alarms; lessons and whether they changed a later result.

```
 Run #12 · running · 4m 10s
 [✓ Explore]─[✓ Dedupe]─[● Prove 2/3]─[ Triage+Fix ]─[ Verify ]─[ Approve ]─[ Learn ]
   5 found     3 unique     48s · 90k
```

Screenshots come from the proof test (same steps, same viewport, before and after).

Tracing: each model call's usage, cost estimate and duration from `stream-json`. No tracing server **(my call)**: self-hosted Langfuse needs 16 GB RAM; Phoenix can be added later in one container.

## Evals

- 50+ cases without 50 agent runs: about 25 results from grouped hunts and clean runs, about 20 no-model cases (dedupe, schema, timeout classing, test weakening, loop detection), about 10 single-call cases (prover, judge, injection).
- Recall, false alarms, proof validity and fix success scored by code against `golden/`.
- Held out: the three Dec 19 bugs.
- LLM judge for "does this finding match this rule violation", checked against 15 to 20 labels made by the owner.
- Trajectory checks, 3 repeat runs, a weakened-agent run that must score lower, before/after table, `EVALS.md`.
- `promptfoo` runs the matrix through a custom `claude -p` provider.
- Model comparison is between Claude models only, unless another key appears.

## Schedule

| By | Must work | Cut first |
|---|---|---|
| Fri Dec 4 | Owed playbook items: "why an agent" paragraph (owner); hand-written loop run live with `claude -p` as a decision-only model (no key needed); short spike of LangGraph against plain code, recorded in DECISIONS. Then TaskDeck: close the `/api/_flags` leak, unique ids, prover (3/3), attribution scoring, one clean run, 10+ cases, README, DECISIONS | Fuzzer Fox, demo script |
| Fri Dec 11 | spike LangGraph on Node 24 first; the `.bughunter/` folder and `hunt <path>` from the start; ClaimDesk with 5 bugs; pipeline with guards and resume; issues list and approve page; then graph; then screenshot slider | slider, then graph, then bugs 5 and 4 |
| Fri Dec 18 | `init`; TaskDeck run as the second target; 3 held-out bugs; evals; scorecard; lessons; recorded demo run | model comparison, promptfoo (use a script), held-out bug 3 |

Playbook items always come before extra features. This is tight: about 10 owner hours before Dec 12.

## Demo, 3 minutes

Problem (every screen right, money wrong); two users reproduce a bug; live graph (a recorded run, labelled as replay); run the failing test live; diff and green test; before/after screenshots; approve; one real earlier rejection and what changed; honest score including misses.

## Changes to current rules

- `CLAUDE.md` golden rule 7 becomes: explorer and prover see no source; fixer sees a source copy; nobody but scoring sees `golden/`.
- Deep Agents and unused LangChain packages are removed; `@langchain/langgraph` and `@langchain/core` stay.
- `PLAN.md` is rewritten from this design.

## Left to the builder

Database schema, API routes, screen layout, prompt wording, file layout, exact table columns.

## Risks

Quota limits on eval runs; LangGraph with its SQLite checkpointer (which pulls `better-sqlite3` 12) is untested on Node 24.0.0; subscription use is for individual use only, so a shared or hosted version needs API keys; business rules given to the agent mirror the bugs, so held-out bugs and clean runs carry the honesty of the score.
