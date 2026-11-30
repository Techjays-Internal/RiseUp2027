# W2: Fix known week-1 defects

## What changed
1. **Caps per hunt** (`src/orchestrator.ts`, `src/hunt.ts`, `src/prover.ts`). One `Budget` (`usd`, `steps`) is made per hunt
   from `max_usd_per_run` and `max_steps_per_persona`; exploring and every test writer draw from it. Each `claude -p`
   gets `--max-budget-usd <what is left>` and is killed when its browser actions pass the steps left. When the budget is
   spent, later writers are not started (`no test written (budget_spent)`). `run.json` now has `budget.steps_used` and
   `estimated_usd` = everything spent. The names were kept; config comments and README say they are per hunt.
   `max_wall_min` stays per model call (said in config and README).
2. **Redact secrets only** (`src/trace.ts`). The "200+ base64 letters" rule is gone; key shapes are listed instead
   (sk-, AIza, GitHub tokens, AWS ids, Slack tokens, JWTs, private keys, Bearer). Also `startRun` now `resolve`s the runs path.
3. **A failed writer call costs one finding** (`src/hunt.ts`). Each writer is in its own try/catch and becomes
   `unproven` with `test writer failed: <message>`. The whole hunt is in try/finally, so `run.json` is always written
   (outcome `error` plus the message, exit 1, if exploring itself fails).
4. **Sandbox allows only the app's port** (`tests/repro/spec.sb`, `src/prover.ts`). `localhost:*` became
   `localhost:<PORT>` with `PORT` = 3000 (`APP_PORT`, the port `tests/repro/playwright.config.ts` starts the app on).
5. **Model errors are loud** (`src/orchestrator.ts`, `src/hunt.ts`, `scripts/eval-week1.ts`). An `is_error` result whose
   text looks like a usage limit, sign-in, billing or overload error, or a run with no result whose stderr says so, throws
   `ModelError`. Claude's stderr is still shown but its tail is now kept. `hunt` prints `Model error, hunt stopped: <message>`,
   writes `run.json` with outcome `model_error`, and exits 3; a writer hitting it stops the hunt too (not an unproven finding).
   `eval:week1` exits 3 if a hunt it starts exits 3, or if the newest run of a case has `model_error`, without writing a score.
   Both scripts take `--config <file>` (used by the tests).

## Tests (each fails without its change)
- `tests/hunt-run.test.ts`: whole hunts against `tests/fixtures/fake-claude/claude` (on PATH) and a tiny stand-in app on a
  free port: failed writer (3), run.json on failure (3), cost cap per hunt (1), step cap per hunt (1), usage-limit reply exits
  3 and prints it (5), limit while writing (5), sign-in error on stderr (5), eval exits 3 with the message (5).
- `tests/redact.test.ts`: a 300-character typed title survives; key-shaped strings are redacted (2).
- `tests/sandbox.test.ts` (macOS): via `runSpec`, a spec reaches the app on 3000, and a spec calling a second local port
  gets `connect EPERM` (4).

Evidence:
- `without-1-2-3-5.log`: the new tests run against the old `src/` and `scripts/` (patched only to accept `--config` and an
  absolute runs path): all 9 fail, each on the defect (exit 0 instead of 3, run.json missing, 3 calls instead of 2, step
  cap not hit, title redacted).
- `without-4-sandbox.log`: the sandbox test with the old `localhost:*` rule: the second port answered (`passed`).
- `with-4-sandbox.log`: with the new rule: `connect EPERM 127.0.0.1:<port>`, test passes.
- `checks.log`: `npm run check`, `npm test` (32 passed), `npm run demo:test` (6 passed), `npm run golden:verify` (all 5 yes/yes).

## Not done / limits
- No live model run in this step (quota): the limit and sign-in texts are matched by pattern from the known Claude Code
  messages ("You've hit your limit", "usage limit reached", "Please run /login", ...), not from a real limit hit today.
- A call killed for steps reports no cost, so `estimated_usd` misses that call's spend.
- The sandbox is still macOS only.

## How to see it
`npx vitest run tests/hunt-run.test.ts tests/redact.test.ts tests/sandbox.test.ts --reporter=verbose`
