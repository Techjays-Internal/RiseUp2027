# PLAN.md: Week 1, "Find and prove" (Dec 1 to 5, 2026)

**Goal for Sat Dec 5:** two personas (Keyboard-Only Kai, Fuzzer Fox) explore TaskDeck with 5 seeded bugs on. Each real bug they find gets a Playwright test that fails 3 out of 3 times, with a video. A score table shows recall and reproduction validity.

**Bootcamp topic this week:** agentic framework (Deep Agents).

Rules: do the tasks in order. Tick a box only when its **Done when** command passes. Commit after each task. Read `CLAUDE.md` first. **Ask before any push.**

Fixing bugs is **not** in Week 1. Do not build the fixer, sandbox, PRs or the error listener yet (stretch only, at the end).

---

## Playbook items (due Fri Dec 4, 6 PM IST)

Order: P1, T0, P2, P3, then T1 onward.

- [ ] **P1. Frame the problem**
  - `README.md`: problem, user, task, what "done" looks like, one paragraph on why this needs an agent and not one LLM call, 5 example inputs with expected behaviour.
  - **Done when:** a model call works with the key from `.env`.

- [ ] **P2. Raw agent loop, no framework** (after T0)
  - `scripts/raw-loop.ts`: model call, tool call, tool result, repeat until done, with a max-steps limit. Plain `fetch` to the model API, 1 or 2 real tools (open a page, read its text). Model comes from `src/config.ts`.
  - **Done when:** it completes one task against a local page, and `DECISIONS.md` notes what was tedious to hand-roll.

- [ ] **P3. Choose the framework**
  - Shortlist 3 against this problem's needs; spike the top 2 (the P2 loop plus one tool, at most 2 hours each).
  - **Done when:** `DECISIONS.md` has options, trade-offs and why this one. If it is not Deep Agents, revise `CLAUDE.md` and this plan before T1.

---

> 2026-12-02: the runtime is headless Claude Code (see `DECISIONS.md`). Read "Deep Agents" and "createDeepAgent" below as that. The step budget is still open.

## Day 0, Tue Dec 1 (evening): setup

- [x] **T0. Scaffold the repo**
  - `git init`; create the folder layout from `CLAUDE.md`; copy in `bughunter.config.yaml`, `personas/`, `golden/` from this pack.
  - Root `package.json` with the exact pins from `CLAUDE.md` (agent table, no `^`), `"type": "module"`, and the scripts listed in `CLAUDE.md` (stubs are fine for now).
  - `.gitignore`: `node_modules`, `.env`, `runs/`, `test-results/`, `playwright-report/`, `demo-app/data/*.db`.
  - `.env.example` with `ANTHROPIC_API_KEY=` (plus commented `OPENAI_API_KEY=`, `GOOGLE_API_KEY=` for Week 3).
  - `npx playwright install chromium`.
  - **Done when:** `npm ci && npm run check && npm test` all exit 0 (one trivial vitest test is fine), and `grep -rn '"\^\|"~' package.json` prints nothing.

## Day 1, Wed Dec 2: the demo app and the answer key

- [x] **T1. TaskDeck, the clean app**
  - `demo-app/`: Express 5 API + SQLite (better-sqlite3) + React 19 UI built with Vite 8, served together on port 3000.
  - Features: list tasks, create (title, due date), edit in a modal, delete (icon button), mark complete, filter (all / open / done), search box, count badge.
  - Seed the DB with 8 synthetic tasks on start (no real names).
  - Baseline tests in `demo-app/tests/baseline.spec.ts`: create, edit, delete, complete, filter all work.
  - **Done when:** `npm run demo:test` passes with no `BUGS` set.

- [x] **T2. Bug flags + the 5 Week 1 bugs**
  - `demo-app/src/bugs.ts` reads `BUGS` env (comma list of ids, e.g. `BUGS=1,2,5,7,8`) on the server and exposes the active set to the UI at `/api/_flags`. Each bug is a small `if (bugOn(n))` branch, nothing more.
  - Implement bugs **1, 2, 5, 7, 8** exactly as specified in `golden/seeded-bugs.json`.
  - The agent must not be able to find bugs by reading flags: `/api/_flags` is only used by the UI bundle and is not linked anywhere; the agent's file access is limited (T5), and bug branches use neutral names (no "bug" in UI text).
  - **Done when:** `npm run demo:test` still passes with no `BUGS` set, and the app starts with `BUGS=1,2,5,7,8 npm run demo:dev`.

- [x] **T3. Oracle tests (the answer key)**
  - For each of bugs 1, 2, 5, 7, 8 write `golden/oracles/bug-<id>.spec.ts`, a Playwright test that asserts the *correct* behaviour from `seeded-bugs.json` (`oracle` field).
  - `scripts/golden-verify.ts`: for each bug, start the app with only that bug on, run its oracle (must **fail**), then with no bugs (must **pass**). Print a table.
  - **Done when:** `npm run golden:verify` prints 5 rows, all `fails-with-bug: yes, passes-without: yes`, exit 0.

## Day 2, Thu Dec 3: the agent explores

- [x] **T4. Config, model and traces**
  - `src/config.ts`: load `bughunter.config.yaml`, validate with zod, export a typed config. Fail fast on unknown keys.
  - `src/model.ts`: the only place that turns `config.model` into a model (pass the `"provider:model"` string to `createDeepAgent`, or build a chat model if needed).
  - `src/trace.ts`: `startRun()` creates `runs/<timestamp>-<persona>/run.json` and appends steps: every model call and tool call, short args, short tool result, latency, token usage, estimated cost. Redact anything that looks like a key (`sk-`, `AIza`, long base64).
  - **Done when:** `npm test` passes new unit tests for config validation (bad model string fails, unknown key fails) and redaction; `npm run hunt -- --dry` prints the resolved config without secrets.

- [x] **T5. Orchestrator + browser tool + Keyboard-Only Kai**
  - `src/tools/browser.ts`: start `@playwright/mcp` (headless, isolated profile, `--save-trace`, viewport from persona) and load its tools with `@langchain/mcp-adapters`.
  - `src/personas.ts`: parse `personas/*.md` (front matter + body) into sub-agent definitions.
  - `src/orchestrator.ts`: `createDeepAgent` with the model from config, a system prompt that says: explore `config.app.url` as the persona, report only behaviour a real user would see as broken, each finding must have numbered repro steps, expected vs actual, and a screenshot path. Output must match the `Finding` zod schema (id, persona, title, severity, steps, expected, actual, evidence).
  - Filesystem backend: `CompositeBackend` with `/repro/` on `tests/repro/`, `virtualMode: true`. No shell backend. Never expose `golden/` or `demo-app/`.
  - Budgets from config: max steps per persona, max dollars per run, wall-clock limit. Stop cleanly and write a coverage note when hit.
  - `src/hunt.ts`: `npm run hunt -- --persona keyboard-kai --bugs 1,2` starts the app with those bugs (child process), runs the persona, writes `runs/<id>/findings.json`, stops the app.
  - **Done when:** that command exits 0 and `findings.json` has at least 1 finding that validates against the schema. Record cost and duration from `run.json` in GOTCHAS.

- [ ] **T6. Fuzzer Fox + dedupe**
  - Add `personas/fuzzer-fox.md` support (already in the pack). `src/dedupe.ts` merges findings with the same page + element + symptom.
  - **Done when:** `npm run hunt -- --persona fuzzer-fox --bugs 5,7,8` exits 0 with at least 1 valid finding, and a unit test shows two near-identical findings merge into one.

## Day 3, Fri Dec 4 morning: prove it

- [ ] **T7. Prover**
  - `src/prover.ts`: for each finding, ask the agent (same model, short prompt with the finding and the app URL) to write `tests/repro/<findingId>.spec.ts` that **asserts the expected behaviour**, so it fails while the bug is present. Playwright config: `video: 'on'`, `trace: 'on'`.
  - Run each repro 3 times against the app with the run's bugs on. Mark `proven` only if it fails 3/3, with an assertion failure (not a timeout or syntax error). Otherwise mark `unproven` and keep it out of the report.
  - Save evidence paths (video, trace) into the finding. Write `runs/<id>/report.md`: one section per proven bug with steps, expected vs actual, test file and video link.
  - **Done when:** `npm run hunt -- --persona keyboard-kai --bugs 1,2 --prove` produces `report.md` with at least 1 proven bug, and every proven bug's test fails 3/3. A unit test proves that a timeout is classed as `unproven`.

- [ ] **T8. Week 1 scoring**
  - `scripts/eval-week1.ts`: for the latest run of each persona, match proven findings to `golden/seeded-bugs.json` (match on `match_hints`; an LLM-free keyword + selector match is fine for Week 1). For each matched bug, also run that repro test **with the bug off**: it should pass (proves the test targets the right bug).
  - Output `runs/score-week1.md`: per persona, recall (found / bugs in scope), false alarms, reproduction validity (fails with bug, passes without), cost and time.
  - Append every proven finding as a case to `golden/cases.jsonl` (`source: "real_finding"`). The golden set grows from day one.
  - Also run one **clean** run (`--bugs none`) to count false alarms.
  - Bring `golden/cases.jsonl` to 10 to 15 cases (write extra ones by hand; do not rely on findings to fill it) and print pass/fail per case.
  - **Done when:** `npm run eval:week1` writes the score table and a pass/fail line per case, there are at least 10 cases, and recall across both personas is at least 3 of 5 bugs.

## Day 3, Fri Dec 4 afternoon: demo and write-up

- [ ] **T9. Demo kit**
  - `npm run demo:week1`: starts the app with `BUGS=1,2,5,7,8`, runs Kai with a visible browser (headed) and streams agent steps to the terminal, then runs the prover and opens `report.md`.
  - Record a backup screen capture of a good run. Keep one proven repro test ready to run live: `npx playwright test tests/repro/<id>.spec.ts`.
  - **Done when:** the demo command runs end to end twice in a row under 6 minutes each.

- [ ] **T10. Write-up material**
  - Fill `GOTCHAS.md` and `REUSE.md` with what happened this week. Draft `docs/writeup-week1.md` with the template sections: What I tried, What worked (and how I checked), What I'd reuse, What I'd warn others about, Docs/Repo links, What I'll demo.
  - **Done when:** the draft exists and every section has at least 2 lines. Anamul submits it by Friday.

- [ ] **T11. Ship (by Fri Dec 4, 6 PM IST)**
  - Fix the worst eval failures. Add an architecture sketch to `README.md` and a reflection to `DECISIONS.md` (what the framework made easy, what it got in the way of).
  - Presentation template and weekly write-up form (links in the bootcamp email).
  - **Done when:** a fresh clone runs by following `README.md` and everything is committed.

## Sat Dec 5: demo

"The persona finds what tests missed." Run `npm run demo:week1`. If live fails, show the backup video and run the saved repro test live.

---

## Stretch (only if all of T0 to T10 are done)

- [ ] **S1. Docker sandbox skeleton** for Week 2: `src/sandbox/docker.ts` with `execute(cmd)` via `docker exec` in a container from `mcr.microsoft.com/playwright:v1.65.1-noble` (verify the tag exists; pin by digest) started with `--network none`; `upload`/`download` via `docker cp`. **Done when:** a vitest test runs `node -e "console.log(1)"` in the container and `curl https://example.com` fails inside it.
- [ ] **S2. Third persona** (Impatient Mobile Ivy) with bug 4 or 10 turned on early.

## Week 2 and 3 preview (do not start)

Playbook requirements, to plan before the fixer work:
- Week 2: tool input validation, timeouts and retries, errors the model can act on, context truncation, loop detection, step and cost caps, confirmation for writes, one prompt-injection test, 25+ cases, average cost and latency.
- Week 3: 50+ cases with a held-out split, code graders plus an LLM judge checked against 15 to 20 hand labels, trajectory checks, 3 repeat runs, before/after table, `EVALS.md`.

Week 2 (demo Dec 12): Docker sandbox, fixer, verifier with a test-weakening check, approval gate, PR via GitHub MCP to a repo Anamul names, error listener on Spotlight or GlitchTip, bugs up to 12, OpenShell timeboxed to Dec 10.
Week 3 (demo Dec 19): Skillsmith rules from rejections, all 20 bugs + 3 clean runs, promptfoo judge with calibration, three-model swap, CI gate.
