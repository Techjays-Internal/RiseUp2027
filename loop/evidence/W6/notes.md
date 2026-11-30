# W6: OWNER, submit Week 1

This is an owner step. A builder cannot submit and cannot confirm the submission. The owner closes it with
`node loop/loop.mjs approve W6 --by-owner` from their own terminal. The driver must be stopped first.

## Reminder for the owner (deadline: Fri Dec 4, 18:00 IST)

1. **Read `loop/evidence/W5/owner-todo.md`.** W5b has not run yet, so W5's to-do is the newest. If W5b is `done` or `blocked` before you submit, read `loop/evidence/W5b/` first: it is newer.
2. **Rewrite the drafted paragraphs in your own words.** `tag-state.log` shows these markers are still in place:
   - `README.md:11`: "Why an agent, not a single LLM call"
   - `DECISIONS.md:43`: "Hand-written loop: what was tedious"
   - `DECISIONS.md:52`: "Reflection on the framework"
   - Also read all of `docs/writeup-week1.md`. "What I'd warn others about" and "What I'll demo" should sound like you. Take every number from `docs/score-week1-*.md`.
   - After that, delete the `<!-- ... Owner: rewrite ... -->` comments.
3. **Submit the tag `week1-submit`.** Today it points to `2bae861` (W5 evidence commit). Since then only loop bookkeeping and W5 evidence have changed (`tag-state.log`, `git diff --stat week1-submit HEAD`). No code has changed. Then, in this order:
   - fetch the work into your own repo with `git fetch ../bug-hunter-loop main --tags && git merge FETCH_HEAD`
   - make the rewrites and commit them
   - move the tag with `git tag -f week1-submit`
   - run `npm run fresh:check -- --ref week1-submit`
   - run `bootcamp-submit check`, then `bootcamp-submit`. Do not push yourself: `bootcamp-submit` pushes.
4. Decide how to talk about the failing target lines (3, 4, 6, 8, 9 and 11). See section 2 of `owner-todo.md`.

## What I did and did not do
- Did: checked where the tag points, what changed since it was set and which rewrite markers remain. I saved the real command output in `tag-state.log` and wrote this reminder.
- Did not: rewrite the owner's paragraphs, move or push the tag, or run `bootcamp-submit`. All of these are owner actions, and pushing breaks golden rule 1.
- Acceptance ("the owner confirms the submission") can only be met by the owner's `approve`.
