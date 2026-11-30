# Owner to-do for the Week 1 submission (deadline Fri Dec 4, 18:00 IST)

This replaces `loop/evidence/W5/owner-todo.md`. The tag `week1-submit` now holds the code after W2, W3 and W4 (moved in W5b; `git log -1 week1-submit`). No step was set aside. Whatever the tag holds at the deadline is what you submit.

## 1. Rewrite in your own words (still marked "Owner: rewrite")
- `README.md`, **"Why an agent, not a single LLM call"** (line 11).
- `DECISIONS.md`, **"Hand-written loop: what was tedious"** and **"Reflection on the framework"** (now near the end, after the new 2026-12-03 entries).
- `docs/writeup-week1.md`: read all of it. "What I'd warn others about" and "What I'll demo" should sound like you. Every number comes from `docs/score-week1-*.md` or `loop/evidence/W4/times.md`. If you change a number, take it from one of those.
- Then delete the `<!-- ... Owner: rewrite ... -->` comments.

## 2. What changed since W5, so you can talk about it
- **Score:** the fourth, gated run (`docs/score-week1-fourth.md`) got 11 of 11 cases, recall 5 of 5, 18 proven tests and 0 wrong. The third run got 9 of 11 with 3 wrong. It was taken after fixing the app, so it is not a blind result. The write-up says so.
- **Fixed defects:** the third run's 3 "wrong" tests were real TaskDeck defects nobody planted: zero-width-space titles, impossible dates, and a dropped submission. They are now fixed, with baseline tests (W3). Limits now apply per hunt, one failed test writer costs only its finding, a usage-limit or sign-in error exits 3, and the test sandbox allows only the app's port (W2).
- **Demo:** `npm run demo:time` ran `demo:week1` twice in 2m 55s and 4m 34s (W4).

## 3. Target lines still failing (`loop/evidence/W5b/target.md`)
- **3, route to source:** still open. A crash on `/index.html` names the bundle in the console, and the agent's allowed tools can read it. A generated test may read `window.__flags`. Both are only flagged: opening another page fails the case. None of the 11 fourth-score hunts did it. Say this plainly; the write-up's "warn others" already does.
- **8, playbook items:** only your rewrites in section 1 are missing, plus `bootcamp-submit check`.
- **11, showcase readiness:** not judged. The builder estimates 7 of 10, held back by lines 3 and 8 and by the score being one tuned run.

## 4. Before submitting
1. In the loop copy: `node loop/loop.mjs status`. If W5b shows `blocked`, read its reason: the tag may hold rejected work.
2. Bring the work back to your own repo (`loop/START.md`, "Getting the work back"):
   `git fetch ../bug-hunter-loop main --tags && git merge FETCH_HEAD`
   If you fetched before, add `-f` to move your local tag: `git fetch -f ../bug-hunter-loop main --tags`.
3. Make your rewrites from section 1, commit, and move the tag to that commit: `git tag -f week1-submit`.
4. Check the tag from a clean clone: `npm run fresh:check -- --ref week1-submit` (about 4 minutes).
5. Run `bootcamp-submit check` and fix anything red. Then run `bootcamp-submit` before 18:00 IST on Fri Dec 4. It pushes, so do not push yourself first.
6. This project needs no `.env`: runs use the Claude Code login. A live hunt on the evaluator's machine needs `claude` signed in.

## 5. For Saturday's show and tell
- Demo command: `npm run demo:week1`. Port 3000 must be free; it opens a visible browser and the report at the end. Timed at 3 to 5 minutes. How many bugs get proven varies (3 and 5 in the two timed runs).
- Fallback: `BUGS=1 npx playwright test --config tests/repro/playwright.config.ts <file>` on a saved test.
- Numbers to quote: `docs/score-week1-fourth.md` (11 of 11, recall 5 of 5, 0 of 18 wrong). Show the first-to-fourth table and say why it is not a blind test.
