# W1: Week 1 baseline and fresh clone

## What I did
- Ran the four existing checks first on `b015bb3` (before any change): `check`, `test` (18 tests), `demo:test` (6), `golden:verify` (5 bugs, each fails with the bug and passes without). All passed; nothing needed fixing.
- Added `npm run fresh:check` (`scripts/fresh-check.ts`):
  1. resolves `--ref` (default `HEAD`) to a commit in this repo and `git clone`s the repo into a new temp folder, then checks out that commit. `git clone` reads only committed objects, so uncommitted or untracked files in the working folder cannot reach the clone;
  2. reads the first ```` ```sh ```` block under `## Setup` in the **clone's** README and runs those commands exactly as written (`npm ci && npm --prefix demo-app ci`, `npx playwright install chromium`). So the check passing means the README setup steps alone are enough; it cannot drift from the README;
  3. runs `npm run check` then `npm test`; stops at the first command that fails, exits 1 and names it; deletes the temp folder (`--keep` keeps it).
- Unit tests in `tests/fresh-check.test.ts`: README parsing, a real git repo with a dirty working folder (clone gets the committed content, not the dirty file, and `--ref` to a tag gets the tag's content), and stop-and-fail on a failing command.
- README: `fresh:check` listed with the other checks. REUSE.md: entry added.

## Evidence (real output)
- `fresh-check.log`: `npm run fresh:check` on `83135c0` (the final code commit): clone, README setup, check, 22 tests passed, `PASSED`.
- `fresh-check-broken.log`: in a throwaway clone, a committed file with a type error plus an **uncommitted** file with another type error. fresh:check exit 1, `FAILED at: npm run check`, and only the committed file's error appears: the uncommitted file never reached the clone.
- `fresh-check-failing-test.log`: in a throwaway clone, a committed failing vitest test. fresh:check exit 1, `FAILED at: npm test` (1 failed, 22 passed).
- `check.log`, `test.log`, `demo-test.log`, `golden-verify.log`: the step's other checks on `83135c0`, all exit 0.

## What I did not do
- No changes to app code, tests or golden: nothing was broken.
- `npx playwright install chromium` in the clone uses the machine's shared browser cache, so it does not prove a download on a machine with no cache. `npm ci` in the clone does a real install from the lockfiles.
- `npm test` takes about 150 s in the fresh clone against about 40 s in the working folder (seen once each); not looked into.

## How to see it
`npm run fresh:check` (about 4 minutes), or `npm run fresh:check -- --ref <tag>`.
