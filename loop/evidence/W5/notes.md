# W5 notes

## What I did
- **Write-up** (`docs/writeup-week1.md`): filled the third-run row from `docs/score-week1-third.md` (9 of 11, 5 of 5, 3 of 21) and named the two failed cases. Added hunt time and cost from the same file, a warning about the route to source, and "not yet timed" for the demo. Removed "(draft)". The owner's own paragraphs are listed in `owner-todo.md`.
- **Checked every claim** in README, DECISIONS and the write-up against code and the runs in the owner's repo (`../bug-hunter/runs`, the 11 third-score runs):
  - README `proof/ (video and Playwright trace)` was false. `runSpec` did `join(process.cwd(), outDir)` with an absolute run folder, so files went to `<repo>/Users/.../proof/` (198 videos in the owner's repo). Fixed with `resolve(outDir)` in `src/prover.ts`. `proof-folder-fix.log` shows video, trace and screenshot now in the given absolute folder.
  - README `run.json (tokens, ...)`: the tokens cover exploring only. Reworded.
  - DECISIONS "8 of 8 escape attempts blocked": nothing saved backed it. Ran a hostile spec again under the real `runSpec` sandbox: 8 of 8 blocked (`sandbox-hostile.log`, spec in `sandbox-hostile.spec.ts.txt`). A dummy `.env` existed only for that run and was deleted.
  - DECISIONS "raw loop live run, 3 model calls, nameless delete button": ran it again live with bug 1. Same result (`raw-loop-live.log`).
  - LangGraph spike runs offline (`spike-langgraph.log`).
- **Target line 3**: tried to find a route with the real Playwright MCP server and the hunt's flags (`agent-route-probe.log`, `agent-route-bundle.log`; scripts saved as `.mjs.txt`). Found a route to the client bundle using only allowed tools. Also found that a generated test may read `window.__flags` and passes the syntax check (`flag-reading-test.log`). Logged in GOTCHAS, not fixed: W2 fixes defects.
- **Flaky test**: `fresh-check.test.ts` timed out at the 5 s default in 2 of 5 full runs. It now has its own 30 s timeout, with no assertion changed. Logged in GOTCHAS.
- `target.md` judges all 11 TARGET lines. `owner-todo.md` covers the rewrites and how to submit (bootcamp-submit).
- Ran check, test, demo:test and golden:verify (logs here). Tagged `week1-submit` last, then ran `fresh:check --ref week1-submit` (`fresh-check-tag.log`).

## What I did not do
- No full eval and no `demo:week1` timing (W3 and W4, and the driver runs those).
- Did not fix the route to source or the false alarms (W2 and W3).

## How to see it
- `git show week1-submit --stat`, `cat loop/evidence/W5/target.md`
- `npm run fresh:check -- --ref week1-submit`
