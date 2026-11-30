# GOTCHAS.md

Surprises, workarounds and version quirks, logged as they happen. Feeds the "What I'd warn others about" section of each Friday write-up.

Format: `- YYYY-MM-DD · area · what happened · what fixed it (or "open")`

## Week 1 (Dec 1–5)
- 2026-12-02 · headless · `--safe-mode` also disables MCP servers · use `--restricted` plus `--strict-mcp-config`
- 2026-12-02 · headless · agent tried `browser_run_code_unsafe` (denied by `dontAsk`) · now also in `--disallowedTools`
- 2026-12-02 · headless · `num_turns` reached 66 to 78 with `--max-turns 40`, so the step budget is not enforced as intended · open
- 2026-12-02 · headless · screenshots land in the working folder, not `--output-dir` · copied into the run after it ends
- 2026-12-02 · cost · Kai run: about 60 s, 390k cached and 40k new input tokens, 7k output, estimated $0.27
- 2026-12-02 · demo app · focus jumped to the top after delete, and Kai rightly reported it · focus now moves to the next card
- 2026-12-02 · tests · vitest picked up Playwright `*.spec.ts` files and failed 6 suites · `vitest.config.ts` includes only `tests/**/*.test.ts`
- 2026-12-02 · node · Node 24.0.0 runs `demo-app/server.ts` directly but warns that type stripping is experimental · harmless
- 2026-12-02 · deps · `npm audit` reports 6 vulnerabilities (3 high, 3 critical); the chains seen (cross-spawn, ws) come via sub-dependencies such as @opencode-ai/sdk and socket.io-client. Not force-fixed: pins stay · open
- 2026-12-03 · eval · first full run: 5 of 11 cases, recall 4 of 5 (`docs/score-week1-first.md`); the causes follow · see each line
- 2026-12-03 · prover · the text-pattern safety check refused ordinary TypeScript (`string[]`, `[..]` inside a regex), so bug 7 was found twice and thrown away · the check now walks the syntax tree (acorn)
- 2026-12-03 · headless · "try 10,000 characters" made the model type them, hit its output limit and stall about 10 minutes · persona and prompts ask for about 1,000 at most
- 2026-12-03 · eval · a hunt stopped by the step limit reported nothing and passed a clean case · a case now fails unless the hunt finished; limit raised to 200 and the agent is told it
- 2026-12-03 · demo app · the agent found three real defects nobody planted: Edit saved a past due date, a half-typed date was silently dropped, a trailing space in Search hid matches · fixed in TaskDeck with a baseline test
- 2026-12-03 · agent · two proven "bugs" were wishes, not defects (no "no results" message; no spoken message after delete, bundled with a focus claim that did not reproduce by hand) · prompts now ask for defects only, one assertion per test. A passing proof shows the behaviour exists, not that it is a bug
- 2026-12-03 · agent · it tried `view-source:` (the browser refused the address) and `/app.js` (404) · told to use only the UI; the case still fails if it strays
- 2026-12-03 · eval · second full run: 6 of 11, recall 5 of 5, wrong tests 8 to 2 (`docs/score-week1-second.md`) · see below
- 2026-12-03 · prover · the writer looked at the app after exploring had changed its data, used a renamed task's title, and the test could never pass; it was still "proven" because it failed earlier · the app now restarts before each test is written
- 2026-12-03 · agent · the test writer opened `/app.js` because only the explorer was told not to · writer told too
- 2026-12-03 · demo app · saving an edit that drops a card out of the search lost keyboard focus (found by the agent on a clean run) · fixed with a baseline test
- 2026-12-03 · limit · "fails 3 of 3" does not show the rest of the test is right: only a run with the bug off does, and a real hunt has no bug switch · open
- 2026-12-03 · prover · videos and traces went to `<repo>/Users/.../proof/` instead of the run folder: `join(cwd, outDir)` with an absolute run path. The report's `proof/1/` link pointed nowhere · `resolve(outDir)`
- 2026-12-03 · agent · route to source found with allowed tools only: open `/index.html` (served without the injected flags, so it crashes), read the console's stack trace, open the bundle it names (`loop/evidence/W5/agent-route-bundle.log`). A generated test may also read `window.__flags` and passes the syntax check · open: only flagged as a stray URL
- 2026-12-03 · tests · `fresh-check.test.ts` "clones the committed repo" timed out at vitest's 5 s default in 2 of 5 full runs (it runs 8 git commands and 2 clones while other files run in parallel); it passes alone. Not a wrong assertion: no assertion changed · the test now has its own 30 s timeout
- 2026-12-03 · budgets · `--max-budget-usd` and the step count were per `claude -p` call, so a hunt with N findings could spend (N+1) times the cap · one budget object per hunt; each call gets what is left
- 2026-12-03 · trace · redacting any 200+ base64 letters also hid fuzz inputs (a 300-letter title), the very evidence a fuzzer bug needs · redact secret shapes only (sk-, AIza, ghp_, AKIA, JWT, Bearer, private keys)
- 2026-12-03 · sandbox · `sandbox-exec` with an output folder under `/tmp` or `/var/folders` failed with EPERM on rmdir: the profile matches real paths (`/private/...`) · pass `realpathSync` paths
- 2026-12-03 · tests · a probe server in the vitest process never answered: `runSpec` uses `spawnSync`, which blocks that process's event loop · run the probe server as a child process
- 2026-12-03 · headless · `claude -p` stderr was passed straight through, so a sign-in error with no result line left only "no result" in our error · stderr is now teed and its tail kept; limit and sign-in text stops the hunt with exit 3
- 2026-12-03 · trace · `startRun` joined `cwd` with the runs path, so an absolute runs path nested under the repo · `resolve(runs)`
- 2026-12-03 · demo app · third run's 3 wrong tests were all real TaskDeck defects nobody planted (`loop/evidence/W3/`): a title of zero-width spaces was saved as a blank task; year 275760 in the date field gave only "Invalid task"; and the Add form's double-submit guard silently dropped a valid task typed while a refused one was still on its way (seen under the prover's tracing, which slows the page) · invisible-only titles are refused, an impossible date says "Due date is not a valid date", a different task now waits its turn instead of being dropped (only an identical one is). Each has a baseline test; the agent's three tests now pass with all bugs off and the empty-title one still fails with bug 5
- 2026-12-03 · eval · `--gate` added: exit 1 unless recall >= 4 of 5, 0 wrong proven tests, every hunt finished. Scoring was not changed

### What changed between score runs (so later scores are not a blind test)
Every score after the first was taken after reading the earlier failures; none is a held-out result. Tables: `docs/score-week1-first.md`, `-second.md`, `-third.md`, `-fourth.md` (the W3 gated run).
- First → second: syntax-tree safety check instead of text patterns; fuzz length capped near 1,000 characters in persona and prompts; unfinished hunts fail their case, step limit 200; prompts ask for defects only, one assertion per test, UI only; TaskDeck fixes (past date in Edit, half-typed date, trailing space in Search).
- Second → third: app restarted before each test is written; the test writer told not to open source or other pages; TaskDeck fix (focus lost on a rename out of the search).
- Third → W3 gated run: TaskDeck fixes for the three wrong tests above (invisible title, impossible date message, dropped submission); `--gate`. No prompt, persona or scoring change.

## Week 2 (Dec 7–12)

## Week 3 (Dec 14–19)
