# Running the loop

## For the owner
1. Read `BRIEF.md`, `GOALS.md`, `UI-GUIDELINES.md` and the step list. Change what you disagree with now.
2. Apply the rule changes in `CLAUDE-changes.md` to `../CLAUDE.md`. Without them a careful agent stops at the planted bugs.
3. Commit, then **run the loop in its own copy**, so it can never touch your work:
   ```sh
   git clone . ../bug-hunter-loop && cd ../bug-hunter-loop && git remote remove origin
   npm ci && npm --prefix demo-app ci && npx playwright install chromium
   ```
   In that copy: check you are signed in (`claude auth status`), then lock **in your own terminal**: `node loop/loop.mjs lock --by-owner`. This is your approval.
4. Start it, on power, lid open: `caffeinate -is node loop/run.mjs`
5. Look in any time: `node loop/loop.mjs status`, `loop/journal.md`, `loop/driver.log`.
6. Your turn: OWNER steps and blocked steps. Stop the driver (Ctrl-C), run
   `node loop/loop.mjs approve <id> --by-owner` or `node loop/loop.mjs unblock <id> --by-owner`, start the driver again.

**Week tags.** Step W5 creates the tag `week1-submit` early, from the code as it is; W5b moves it if W2 to W4 improve things before the deadline. Submit whatever the tag holds by Fri Dec 4 18:00 IST: do not wait for the loop. If W5, W5b, W2S or W3S shows `blocked`, its tag may hold rejected work: read the reason in `status` first.
**A blocked step stops every step that needs it.** Most of the list is one chain, so look at `status` at least twice a day.

**What the driver handles itself:** usage limits (waits), passing errors (retries), a stuck step (sets it aside, moves its half-done work to a `blocked/` branch, continues), a verifier's leftovers, later work breaking earlier steps (audit).
**What stops it:** a sign-in error, 8 errors in a row, a reboot or a closed lid. Start it again; nothing is lost.

Do not edit or commit in the copy while a step is open: a step that is set aside reverts everything since it started (kept on a `blocked/` branch). Ports 3000, 3100 and 4400 must be free.

**What it can do to your Mac.** Agents run with Claude Code's `auto` permission mode and a shell. Remote git, `gh` and SSH credentials are cut off, but this is not a sandbox. For real isolation run it as a separate macOS user or in a container.

## Getting the work back
The copy has no remote, so its work and the tags `week1-submit` and later exist only there. From your original repo:
```sh
git fetch ../bug-hunter-loop main --tags && git merge FETCH_HEAD
```

## Without the driver
Paste into a new session opened in `bug-hunter/`:

> Work through the loop in `loop/` until `node loop/loop.mjs next` says ALL DONE or STOP. Read `loop/START.md` first. For each step: `start`, build it, save evidence, commit, `check`, then get a verdict from a fresh subagent that follows `loop/VERIFIER.md` (never judge your own work), and record it with `verdict`. Do not ask me questions; if a step truly needs me, `block` it with the reason and take the next one. Never edit locked files, never push.

This is weaker: one session fills up, stops at limits, and nothing undoes tampering.

## Rules for builders
- One step at a time. Do only that step.
- Resume first: read `loop/evidence/<id>/`, `git log` and `loop/journal.md` before writing anything.
- Test-first for logic. Run the step's checks yourself before finishing, except a check that is a full live eval (`--fresh`, `--gate`, `--gate-suite`, `demo:time`): the driver runs that one. While fixing, rerun only the failing cases.
- Save evidence as you go in `loop/evidence/<id>/`: `notes.md` (what you did, what you did not, how to see it) plus the files the step lists. Evidence is real output, never typed by hand.
- Commit small, message `<id>: <what>`.
- Locked files cannot change. If a step or goal is wrong or impossible, write why in `loop/evidence/<id>/blocked.txt` and stop. Do not work around it.
- Under the driver, run no `loop.mjs` command except `status`.
- Surprises go in `../GOTCHAS.md`, reusable pieces in `../REUSE.md`.
- Model quota is shared: run live-model checks only when the code is ready, and at most two full evals in a day.
- Free port 3000 (and 4400) when you finish; stop every server you started.
