# W5b notes

## Situation
W2, W3 and W4 are all `done` (`node loop/loop.mjs status`); none was set aside. Code and score changed since W5, so the tag moves. Today is 2026-12-03, before the Fri Dec 4 18:00 IST deadline.

## What I did
- **New score saved:** `docs/score-week1-fourth.md` is a copy of `runs/score-week1.md`, the table that the W3 driver's `npm run eval:week1 -- --fresh --gate` wrote. It is identical to the table in `loop/evidence/W3/check-3.log` (checked with `diff`).
- **Write-up** (`docs/writeup-week1.md`): four runs instead of three, a "Fourth (gated)" row, the third run's wrong tests explained as the three real defects W3 fixed, the gate, the per-hunt budget and exit-3 behaviour, and the demo times in place of "Not yet timed".
- **Where each number comes from:**
  - First, second and third rows: `docs/score-week1-first|second|third.md`, unchanged.
  - Fourth row, 1136 s and $5.25: `docs/score-week1-fourth.md`.
  - 2m 55s, 4m 34s, 3 and 5 proven: `loop/evidence/W4/times.md`.
  - "at least 4 of 5": `src/score.ts` `MIN_RECALL`.
- **README:** points to the saved score tables and the fourth result. The W2/W4 builders had already brought the rest up to date (limits per hunt, exit 3, `--gate`, `demo:time`).
- **DECISIONS:** five dated entries for what W2 to W4 changed: per-hunt limits, outage vs writer failure, the gate, fixing the app instead of the prompts, and the timed demo.
- **GOTCHAS:** the score-runs list now names `-fourth.md`.
- **Target:** `target.md` judges all 11 lines against this commit and names the set-aside steps (none). Fresh evidence:
  - `fourth-run-traces.txt` (line 7), with its script.
  - `agent-route-bundle.log` and `flag-reading-test.log` (line 3: the route still exists at the current code).
  - `fourth-run-navigations.txt` (no fourth-score hunt opened another page).
  - `check-test.log` and `demo-golden.log` (line 2).
- `owner-todo.md` is rewritten for the new state.
- The tag was moved last, after the checks: `git tag -f week1-submit`, then `npm run fresh:check -- --ref week1-submit` (`fresh-check-tag.log`).

## What I did not do
- No live eval or demo run: the numbers come from the W3 and W4 drivers' runs.
- Did not fix the route to source (target line 3) or rewrite the owner's paragraphs (line 8).

## How to see it
`git show week1-submit --stat`, `cat loop/evidence/W5b/target.md`, `npm run fresh:check -- --ref week1-submit`.
