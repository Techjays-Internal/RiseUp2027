# Owner to-do for the Week 1 submission (deadline Fri Dec 4, 18:00 IST)

The tag `week1-submit` holds the code as it is after W5. W5b moves it if W2 to W4 improve things first. Whatever the tag holds at the deadline is what you submit.

## 1. Rewrite in your own words (marked "Owner: rewrite" in the files)
- `README.md`, **"Why an agent, not a single LLM call"**: the paragraph is Claude's draft. The playbook asks for your own answer.
- `DECISIONS.md`, **"Hand-written loop: what was tedious"**: Claude drafted it from the code and one live run. Say what *you* found tedious.
- `DECISIONS.md`, **"Reflection on the framework"**: Claude's draft; the playbook asks for your reflection.
- `docs/writeup-week1.md`: read all of it. "What I'd warn others about" and "What I'll demo" should sound like you. Every number in it comes from `docs/score-week1-*.md`. If you change a number, change it from a score file.
- Then delete the `<!-- ... Owner: rewrite ... -->` comments.

## 2. Decide what to say about the failing target lines
`loop/evidence/W5/target.md` judges `docs/TARGET.md`. Lines 3, 4, 6, 8, 9 and 11 fail today:
- **3, route to source:** the agent can reach the client bundle with its allowed tools (crash page, then console stack trace, then the bundle). A generated test can read `window.__flags`. Both are flagged or possible, not blocked. Consider saying so in the write-up's "warn others", which already has a line on it, and in your demo talk.
- **4 and 6, false alarms:** 3 wrong tests of 21. fuzzer-fox proved 2 false alarms on the clean run. W2 and W3 work on these. If they do not land by Friday, the write-up already shows the honest third-run numbers.
- **9, demo timing:** `npm run demo:week1` has never been timed. W4 does it. If W4 has not passed by Friday, rehearse the fallback in the write-up (run one saved test with `BUGS=1`).

## 3. Before submitting
1. In the loop copy: `node loop/loop.mjs status`. If W5b shows `blocked`, read its reason: the tag may hold rejected work.
2. Bring the work back to your own repo (see `loop/START.md`, "Getting the work back"):
   `git fetch ../bug-hunter-loop main --tags && git merge FETCH_HEAD`
3. Check the tag works from a clean clone: `npm run fresh:check -- --ref week1-submit` (about 4 minutes).
4. Make your rewrites from step 1 in your repo, commit, and move the tag to that commit: `git tag -f week1-submit`. Run `fresh:check` again.
5. Run `bootcamp-submit check` and fix anything red. It has not been run from this repo yet.
6. Run `bootcamp-submit` before 18:00 IST on Fri Dec 4. It freezes the code on a locked branch, so pushing is its job: do not push yourself first.
7. The evaluator copies `.env` files, but this project needs none: runs use the Claude Code login. Make sure the evaluator's machine has `claude` signed in, or tell the lead that a live hunt needs it.

## 4. For Saturday's show and tell
- Demo command: `npm run demo:week1` (port 3000 must be free; a visible browser; the report opens at the end).
- Numbers to quote: `docs/score-week1-third.md` (9 of 11 cases, recall 5 of 5, 3 of 21 wrong tests), unless W3 saves a newer score.
