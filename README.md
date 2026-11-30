# Bug Hunter

An AI QA team for our own web apps: a persona agent explores a running app, and a bug counts only when a Playwright test for it fails 3 out of 3 times.

## Problem
- **User:** a developer who wants bugs found before real users hit them.
- **Task:** explore a running app as a particular kind of user and report what is broken.
- **Done:** every reported bug has a test that fails 3 of 3 times while the bug is there and passes once it is gone.

## Why an agent, not a single LLM call
Asking an AI one question is not enough, because it cannot see the app. To find a bug you have to click, look at what happened, and then decide what to try next. An agent does exactly that, step by step. Afterwards each bug it reports is turned into a normal test, so anyone can check it without AI.

## Example inputs
| Persona, bugs on | Expected behaviour |
| --- | --- |
| keyboard-kai, 1 | Proves the delete button has no accessible name |
| keyboard-kai, 2 | Proves the edit dialog loses focus or ignores Escape |
| fuzzer-fox, 5 | Proves an empty title creates a blank task |
| fuzzer-fox, 8 | Proves HTML in a title is rendered |
| fuzzer-fox, none | Proves nothing |

## How it works
```
persona + running app ─▶ explore (claude -p + browser only) ─▶ findings
findings ─▶ write a test (claude -p) ─▶ run it 3 times (code) ─▶ proven or unproven
proven tests ─▶ eval: run with no bugs and with each bug alone (code) ─▶ score
```

| Path | What it holds |
| --- | --- |
| `src/hunt.ts` | one run: explore, then prove |
| `src/orchestrator.ts` | headless Claude Code, locked down to browser actions, with step, cost and time limits |
| `src/prover.ts` | writes tests, checks what they may contain, runs them, classifies |
| `src/score.ts`, `scripts/eval-week1.ts` | pass/fail per eval case |
| `src/raw-loop.ts`, `scripts/raw-loop.ts` | the agent loop written by hand |
| `demo-app/` | TaskDeck, a synthetic app with five bugs that can be switched on |
| `golden/` | answer key and eval cases; the agent cannot reach it |

## Setup
Needs Node.js 24 and [Claude Code](https://code.claude.com/docs/en/overview) installed and signed in (`claude auth status`). No API key is needed; runs use the signed-in plan's quota.

```sh
npm ci && npm --prefix demo-app ci
npx playwright install chromium
```

## Run the agent
Port 3000 must be free.

```sh
npm run hunt -- --persona keyboard-kai --bugs 1,2 --prove
npm run demo:week1      # all five bugs, visible browser, opens the report
npm run demo:time       # demo:week1 twice; fails on a failed run, a run of 6 minutes or more, or no proven bug
```

Personas: `keyboard-kai`, `fuzzer-fox`. Bugs: `1,2,5,7,8` or `none`.

Limits per hunt (`budgets` in `bughunter.config.yaml`): `max_usd_per_run` and `max_steps_per_persona` cover the whole hunt, exploring and every test writer together; each model call gets only what is left, and once it is spent the remaining findings stay unproven (`no test written (budget_spent)`). The cost is the model's own estimate and a call stopped for steps reports none. `max_wall_min` is per model call.

If one test-writing call fails, that finding is recorded as unproven and the hunt goes on; `run.json` is always written. A usage limit, sign-in or billing error is different: it says nothing about the app, so `hunt` stops, prints the model's message and exits with code 3 (`run.json` outcome `model_error`), and `eval:week1` stops with code 3 instead of scoring it as missed bugs.

Each run writes to `runs/<time>-<persona>/`:
`findings.json`, `proofs.json`, `report.md`, `run.json` (outcome, explore tokens and time, estimated cost and steps used of the whole run), `trace.jsonl` (secret-shaped strings such as API keys redacted, everything else kept; every model message with its tokens, tool call and result, with milliseconds since start, for exploring and for test writing), `evidence/` (screenshots, page snapshots, console logs) and `proof/` (video and Playwright trace of each test run). Tests land in `tests/repro/`.

## Run the evals
```sh
npm run eval:week1 -- --fresh   # all 11 cases, hunting again (about 20 minutes of model time)
npm run eval:week1              # re-score existing runs
npm run eval:week1 -- --fresh --gate   # also exit 1 unless the Week 1 target holds
```

`--gate` fails (exit 1, reasons on stderr; the table is still written) unless recall is at least 4 of 5 planted bugs, no proven test is wrong (fails with all bugs off, or matches no planted bug), and every case's hunt finished.

The table is written to `runs/score-week1.md`. Saved scores: `docs/score-week1-first.md` to `-fourth.md` (the fourth is the gated run: 11 of 11 cases, recall 5 of 5, 0 wrong tests). Other checks: `npm test` (our code), `npm run demo:test` (the demo app), `npm run golden:verify` (the answer key), `npm run fresh:check` (clones the last commit into a temp folder, runs the Setup commands above as written, then `check` and `test`; add `-- --ref <tag>` for a tag; about 4 minutes).

## The hand-written loop
```sh
BUGS=1 npm run demo:dev     # terminal 1
npx tsx scripts/raw-loop.ts # terminal 2
```

## Limits
- One small demo app and five planted bugs: the score says little about other apps.
- Generated tests run on your machine. Their syntax tree is checked, and on macOS they run under `sandbox-exec` (`tests/repro/spec.sb`): the app's port on localhost only (no other local service), writes only to their output folders, no reading the home folder or the answer key. On other systems there is only the check, so use a container there.
- The browser's allowed-origin setting is not a security boundary.
- The agent sees no source files, but the app's bundled JavaScript is reachable through the browser (a crash page names its address in the console). A hunt that opens any page other than the front page is flagged and its eval case fails; it is not blocked.
- Nothing is fixed yet; this week finds and proves.
