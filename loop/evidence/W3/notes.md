# W3: Week 1 eval meets the target

## What I did
1. **`--gate`** for `npm run eval:week1` (`scripts/eval-week1.ts`, rule in `src/score.ts` `gate()`). After the table is
   written, the eval exits 1 with `Gate failed: <reasons>` on stderr unless:
   recall is at least 4 of 5 planted bugs (`MIN_RECALL`, from `docs/TARGET.md` line 6), no proven test is wrong
   (the existing `falseAlarms`: fails with all bugs off, or matches no planted bug), and every case's hunt finished
   (outcome `success`; a case with no run counts as unfinished). Otherwise it prints `Gate passed`. Scoring itself is unchanged.
   - `tests/score.test.ts`: `gate()` passes at 4/5 and 5/5, fails at 3/5, at 1 wrong test, at an unfinished hunt.
   - `tests/hunt-run.test.ts`: the real script on 11 saved runs that proved nothing (one stopped at `step_limit`):
     without `--gate` exit 0, with `--gate` exit 1 naming recall 0 of 5 and the unfinished case.
2. **Real causes of the third run's 3 wrong tests** (`docs/score-week1-third.md`). I read the three tests and their
   all-bugs-off failures in the original repo's saved runs. Each was a real TaskDeck defect nobody planted, not a bad test:
   - `w1-clean-2` #1: a title of three zero-width spaces was saved as a blank task. Now refused ("Title is required").
     Bug 5 still switches the check off.
   - `w1-clean-2` #2: year 275760 in the date field gave only "Invalid task". Now "Due date is not a valid date"
     (also for impossible dates like 31 February).
   - `w1-pair-5-8` #2: the Add form's double-submit guard dropped *any* submission while one was in flight, so a valid
     task typed right after a refused one was silently lost (the title stayed in the box, nothing saved). Now only an
     identical copy (a double click) is dropped; a different task waits for the one before it. The form is cleared only
     if it still holds the task that was saved.
   - Baseline tests for each in `demo-app/tests/baseline.spec.ts` (the dropped-task one simulates a slow network with
     `page.route`, as the race needs one), plus one that a double click still creates one task.
3. GOTCHAS.md: the three defects, `--gate`, and a "What changed between score runs" list (first → second → third →
   this gated run), saying no later score is a blind test.
4. README: `--gate` documented.

## Evidence
- `third-run-wrong-tests-after-fix.log`: the agent's three wrong tests, copied from the third run, run with all bugs
  off in 3 separate runs (fresh app each): 3/3 pass every time; the empty-title one fails with bug 5 on (it is a
  correct bug-5 test); and on the code before the fix all three fail. (`--repeat-each` was not used: it shares one app,
  and the test counts the 8 seed tasks.)
- `checks.log`: `npm run check` (exit 0), `npm test` (34 passed), `npm run demo:test` (10 passed),
  `npm run golden:verify` (all 5 bugs: oracle fails with the bug, passes without).

## Not done here
- The live gated run `npm run eval:week1 -- --fresh --gate` is left to the driver (rule: builders do not run full live
  evals). Whether it passes depends on the model: a fuzzer can find another real defect on a clean run, which the gate
  rightly counts as a wrong test.
- No prompt, persona or scoring changes in this step.

## How to see it
`npx vitest run tests/score.test.ts tests/hunt-run.test.ts -t gate`; `npm run demo:test`.
