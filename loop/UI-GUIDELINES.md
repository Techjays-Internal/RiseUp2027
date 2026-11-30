# Bug Hunter dashboard: UI and flow specification

Binding for the build and for verification. Source of product truth: `docs/superpowers/specs/2026-12-02-bug-hunter-v2-design.md`.
`UI-n` marks a testable rule. The table in section 14 gives the check and priority. **(my call)** = not decided by the owner. All token values (section 3), status labels (5) and strings (10) are also my calls.
If this file and the code's data disagree, change the data layer, never invent a value on screen.

Users: a developer or lead using it, and a room watching a 3-minute demo on a projector.
The point of the product: **proof, human approval, honest numbers.**

## 1. Principles
1. Evidence before claims. Every "proven" or "verified" sits next to the test runs that back it.
2. A human decides. Nothing is approved by default, by shortcut or in bulk.
3. Misses and false alarms get the same size and place as wins.
4. Words first, colour second.
5. Plain and still. No decorative animation, gradients or marketing copy.

- **UI-1** Every value on screen comes from files or tables written by a real run or a real scoring run. The product ships no sample, seed, placeholder or mock data. A missing value shows `Not recorded`, never `0` or a guess.
- **UI-2** The server reads one data folder, set by `BH_DATA_DIR`, default the project root's `runs/` **(my call)**. Test fixtures live under `tests/` and are used only by pointing `BH_DATA_DIR` at a temporary copy. The server never reads `golden/`.
- **UI-3** The server listens on `127.0.0.1:4400` only **(my call)**. Port 3000 belongs to the app under test. The dashboard loads nothing from the internet (no CDN, web fonts or analytics).

## 2. Data the screens need
Builder chooses schema and routes. These fields must exist; names are suggestions. Today's files (`run.json`, `findings.json`, `proofs.json`, `trace.jsonl`) cover only part, so the pipeline must record the rest.

| Record | Fields |
|---|---|
| Run | id, project, status, statusReason, startedAt, endedAt, durationMs, model, tokens (input, output, cacheRead, cacheWrite), estimatedUsd, bugVariant, strayUrls |
| Stage | runId, name, status, startedAt, durationMs, attempt, progress (done, total), tokens, estimatedUsd, summary, error |
| Issue | id, runId, title, severity (`low`/`medium`/`high`), rule (number and text), scope (company or similar, optional), status, statusReason, persona, steps, expected, actual |
| Proof | testPath, testCode, runs before fix (result, message), runs after fix, screenshots before and after, video, trace path |
| Fix | rootCause, diff (patch file), diffHash, changedFiles, verify checks (name, result, detail), verifiedDiffHash |
| Decision | issueId, decision, reason, diffHash, decidedAt |
| Lesson | text, fromIssueId, createdAt, usedInRunIds |
| Score | createdAt, runIds, cases (name, split `tuned`/`held-out`/`clean`, pass, note), planted, found, proven, fixed, falseAlarms, missed |
| Event | runId, ms since run start, stage, issueId, type, payload (enough to rebuild the run screen at any moment) |

Score is written as JSON by the scoring script. Week-1 run folders without stages are not imported **(my call)**.

## 3. Design tokens
Use shadcn's CSS variables. Set these values. Light is the default, for projectors **(my call)**.

| Token | Light | Dark | Use |
|---|---|---|---|
| background | `#FFFFFF` | `#09090B` | page |
| card | `#F4F4F5` | `#18181B` | panels |
| foreground | `#18181B` | `#FAFAFA` | text |
| muted-foreground | `#52525B` | `#A1A1AA` | secondary text |
| border | `#D4D4D8` | `#3F3F46` | dividers |
| input | `#71717A` | `#71717A` | control outlines |
| primary / on-primary | `#1D4ED8` / `#FFFFFF` | `#60A5FA` / `#09090B` | main button, links |
| ring | `#1D4ED8` | `#60A5FA` | focus |
| success | `#166534` | `#4ADE80` | passed, fixed |
| danger | `#B91C1C` | `#F87171` | failed, high severity |
| warning | `#92400E` | `#FBBF24` | needs a human, incomplete |
| info | `#1D4ED8` | `#60A5FA` | running |
| neutral | `#52525B` | `#A1A1AA` | pending, skipped |

Type: system UI stack; code in `ui-monospace, SFMono-Regular, Menlo, monospace`. Sizes px/line: 14/20 (code and table meta only), 16/24 body, 20/28 section head, 24/32 page title, 40/48 scorecard numbers. Weights 400 and 600. Numbers use `tabular-nums`.
Spacing: 4, 8, 12, 16, 24, 32, 48. Radius: 4 (badges), 8 (controls, cards). No shadows except dialogs.

- **UI-4** Status is always shown by one `StatusBadge` component: icon (lucide) + word + colour. Colour alone never carries meaning, including graph nodes, test results, severity and diff pixels (state the count in text).
- **UI-5** No text below 14px. Body is 16px.
- **UI-6** A theme toggle switches light and dark and is remembered.

## 4. Layout, navigation, routes
```
| Bug Hunter   Issues (2 need you)   Runs   Scorecard        [Theme]  ● Live |
|------------------------------------------------------------------------------|
|  Page title (h1)                                                             |
|  content, max width 1280, 24px padding                                       |
```

| Route | Screen |
|---|---|
| `/` | redirects to `/issues` |
| `/issues` (`?show=needs-you\|all&project=`) | Issues |
| `/issues/:issueId` | Issue detail |
| `/runs` (`?project=`) | Run list **(my call)** |
| `/runs/:runId` (`?stage=`, `?replay=1`) | Run graph |
| `/scorecard` | Scorecard and lessons |

- **UI-7** All six routes work on direct load, reload and browser back. Unknown ids show `Run not found.` or `Issue not found.` with a link back.
- **UI-8** The header shows the count of issues awaiting approval on every page, and a connection state: `Live`, `Reconnecting…` or `Offline`.
- **UI-9** Each route sets its own `document.title` (`<page> · Bug Hunter`) and has one `h1`.

## 5. Status vocabulary
Use exactly these labels. No synonyms anywhere.

| Run status | Label | Meaning |
|---|---|---|
| running | `Running` | a live process owns it |
| waiting | `Needs approval` | at least one fix awaits a human |
| completed | `Completed` | every stage finished or was skipped |
| incomplete | `Incomplete` | a step, cost or time limit stopped it |
| interrupted | `Interrupted` | process gone before the end; can resume |
| failed | `Failed` | an error stopped it |

Stages, in order: `Explore, Dedupe, Prove, Triage, Fix, Verify, Approve, Learn`. Triage and Fix may share one node `Triage + Fix` if the pipeline runs them as one **(my call)**.
Stage status: `Pending`, `Running`, `Waiting for you` (Approve only), `Done`, `Failed`, `Skipped`. A retry shows as `attempt 2`.

| Issue status | Label |
|---|---|
| found | `Found` (reported, not proven yet) |
| proving | `Proving` |
| unproven | `Not proven` (+ reason) |
| proven | `Proven` |
| fixing | `Fixing` (includes verify) |
| fix_failed | `Fix failed` (+ reason) |
| awaiting_approval | `Needs approval` |
| approved | `Fixed (patch saved)` |
| rejected | `Rejected` |

- **UI-10** The UI offers only these state changes: issue `Needs approval` to approved or rejected; run `Interrupted` to resume. No start, stop, delete, edit, re-open or retry buttons **(my call)**.
- **UI-11** `Not proven`, `Fix failed`, `Rejected`, `Incomplete` and `Failed` always show their reason as text.

## 6. Screens
Common rules:
- **UI-12** Every screen has: loading (skeleton after 200 ms), empty (string from section 10), error (`role="alert"`, what failed, `Try again` button). An error never shows as empty.
- **UI-13** Long content never breaks layout: titles clamp to 2 lines in lists and show in full on detail; unbroken strings wrap (`overflow-wrap:anywhere`); code, diffs and traces scroll inside their own box; no page-level horizontal scroll with a 500-character title.
- **UI-14** Running screens update from server-sent events with no reload. On reconnect the screen refetches full state, so no event is lost or shown twice.

### 6.1 Issues
```
 Issues                         [Needs you (2)] [All]     Project [claimdesk v]
 Severity  Title                              Scope       State          Run
 ▲ High    Approval survives an amount edit   Quillfern   ◆ Needs appr.  12
 ● Medium  Export downloads across companies  Brackenmoor ✕ Not proven   12
```
- **UI-15** Columns: severity, title (link to detail), scope, state, run (link). Scope column is hidden if no issue has one **(my call, keeps the tool generic)**.
- **UI-16** Order: `Needs approval` first, then severity high to low, then newest. All states are listed under `All`, including `Not proven` and `Rejected`.
- Live: rows change state in place. Rows do not reorder until reload or filter change, so a click cannot land on the wrong row **(my call)**.
- Long: render all rows up to 200, then a `Show more` button.

### 6.2 Run list and run graph
`/runs`: one row per run: id, project, status, started, duration, estimated cost, counts found/proven/fixed. Newest first.

```
 Run #12 · claimdesk · ● Running · 4m 10s · 90k tokens · est. $0.42     [Replay]
 [✓ Explore]─[✓ Dedupe]─[● Prove 2/3]─[Triage+Fix]─[Verify]─[Approve]─[Learn]
   5 found     3 unique    48s · 90k
 Stages (table: stage, status, time, tokens, est. cost, attempt)
 Selected: Prove
   summary · error if any · issues in this stage (links) · latest events
```
- **UI-17** Graph (`@xyflow/react`): one node per stage with name, status badge, duration, tokens, estimated cost and progress. Not draggable or connectable. Fits all nodes in view at 1280px with no panning.
- **UI-18** A stage table under the graph gives the same data as text. Selecting a node or row opens its result and sets `?stage=`.
- **UI-19** Header totals equal the sum of the stage values. Cost is always labelled `est.`, with the note `Estimated at API prices. Not a bill.` Tokens = input + output + cache read + cache write; the breakdown is shown for the selected stage.
- **UI-20** While running, the elapsed time ticks every second and the current node is marked. A stage with no output yet says `Working. No result yet.` No invented progress bars or time estimates.
- Empty: no runs yet. Error: a `Failed` stage shows its error text. `Incomplete` shows which limit.
- **UI-21** If `strayUrls` is not empty, the run header shows `Agent opened N pages outside the allowed start.`

Replay (past runs only, never a running one):
- **UI-22** `Replay` rebuilds the graph from recorded events in order. Controls: `Play`/`Pause`, `Restart`, speed `1x 10x 30x` (default 10x **(my call)**), `Exit replay`. Idle gaps are not shortened or invented.
- **UI-23** Throughout replay a banner reads `Replay of run #12, recorded 3 Dec 2026. Nothing is running now.` The header never says `Live` for this view (it shows `Replay`), and no Approve, Reject or Resume control is shown.

### 6.3 Issue detail
```
 ◆ Needs approval · ▲ High · Quillfern · run #12
 Approval survives an amount edit
 Rule 2: Changing amounts, lines or cost centre voids earlier approvals.
 Steps 1..n          | Expected: ...        | Actual: ...
 Proof     Before fix: ✕ failed ✕ failed ✕ failed    After fix: ✓ ✓ ✓
           failure message · [Show test code] · video · trace command [Copy]
 Fix       root cause · files changed (2) · diff
 Checks    ✓ proof test 3/3  ✓ tests unchanged  ✓ existing tests  ✓ invariants
 Screens   [Before]               [After]            [Side by side|Slider|Diff]
 Decision  Diff 3f9a1c20b7de        [Reject…]  [Approve fix…]
```
- **UI-24** Order top to bottom: status and title, rule, report (steps, expected, actual), proof, fix, checks, screenshots, decision. A sticky link `Go to decision` appears when approval is needed **(my call)**.
- **UI-25** Proof shows each run's result separately with the real failure message. Fewer than all-fail before or all-pass after is shown as is, never summarised as "proven" or "passed".
- **UI-26** Diff uses `react-diff-viewer-continued`, split view at 1280px and unified below, every changed file listed with its path. Files over 400 changed lines may start collapsed.
- **UI-27** Checks list every verify check with pass, fail or `Not run` plus why (for example `No existing tests ran: this project has no test command.`). `Not run` is never styled as a pass.
- **UI-28** Before and after screenshots sit side by side, each labelled, each opening full size. Missing after-image: `No "after" yet. It is taken when the fix passes verify.`
- **UI-29** Adds `Slider` (`react-compare-slider`) and `Diff` (`pixelmatch`) views. Diff view states `N pixels differ`; if 0, `No visible difference. This bug may not show on screen.` If sizes differ, say so and offer side by side only.
- States: earlier stages not reached show their section with `Not reached yet.`, not hidden. After a decision the Decision section shows the record: decision, time, reason, diff hash. No name: there is one local user.

### 6.4 Scorecard and lessons
```
 Scorecard · scored 3 Dec 2026 · 11 cases                    [which runs v]
 Found        Proven       Fixed        False alarms   Missed
 4 of 5       4 of 5       3 of 5       2              1
 Tuned bugs: 4 of 5        Held-out bugs: 1 of 3        Clean runs: 1 of 2
 Cases: name · split · pass/fail · note
 Lessons: text · from issue · used in runs · what changed
```
(Numbers above are layout only. Never copy them into code.)
- **UI-30** The five top numbers have equal size and style. Counts are shown as `x of y`, never a percentage alone. `Missed` and `False alarms` are never hidden when zero.
- **UI-31** Tuned, held-out and clean results are separate figures, never pooled only. A split with no cases says `Not measured`.
- **UI-32** Every case is listed, failed cases first, with its note. The date and the run ids behind the score are shown. The latest score is shown by default, not the best one.
- **UI-33** Lessons list each lesson, the rejection it came from and the runs whose prompts included it.
- **UI-34** "What changed" shows a later result only if recorded; else `No later run has used this yet.` It says "included in", never "caused".

## 7. Flows
**A. Open an issue and approve a fix**
1. `/issues` (default `Needs you`). Click the title.
2. Read rule, proof, diff, checks, screenshots. Press `Approve fix…`.
3. Dialog: title, files changed, checks summary, short diff hash, `The patch is saved to a file. Your project folder is not changed.` Focus starts on `Cancel`.
4. Press `Approve fix`. Button shows `Approving…` and is disabled.
5. Server confirms. Badge becomes `Fixed (patch saved)`, patch path shown, header count drops. No automatic jump to another issue.

**B. Reject with a reason**
1. On the issue press `Reject…`.
2. Dialog with a labelled textarea `Why is this fix wrong?`, helper `Bug Hunter saves this to lessons.md. Later runs read it.`
3. `Reject fix` is disabled until the trimmed reason has 10 to 500 characters **(my call)**.
4. On success: `Rejected`, reason shown, lesson appears in `/scorecard` when the learn stage has run.

**C. Watch a live run** Start it from the terminal (the UI does not start runs **(my call)**). It appears in `/runs` within 2 s without reload. Open it; nodes change as stages progress. When Approve is `Waiting for you`, the node links to the issue.

**D. Replay a past run** `/runs`, open a finished run, press `Replay`. Watch. `Exit replay` returns to final state.

**E. Resume a killed run**
1. The run shows `Interrupted` (detected within 10 s of the process ending) with `Stopped during Prove. Finished stages are kept.`
2. Press `Resume run`. It disables at once. Server starts the run from its checkpoint.
3. Status `Running`; finished stages stay `Done` with their original times and cost; the interrupted stage shows `attempt 2`.
4. If it cannot start, show the real error; status stays `Interrupted`.

**F. Compare before and after** On the issue, `Screens`: side by side by default; switch to `Slider` (arrow keys move it) or `Diff`.

- **UI-35** Flow A works end to end and writes a decision and a patch file.
- **UI-36** Flow B works end to end and the reason is stored.
- **UI-37** Flow C: stage changes appear within 2 s of being recorded.
- **UI-38** Flow E: resume keeps finished stages, and a second resume of the same run is refused by the server (HTTP 409).
- **UI-39** The proof section shows a copyable command that runs the proof test and one that opens the trace (`npx playwright show-trace <path>`). The UI does not execute either **(my call; the demo's "run the test live" is done in a terminal)**.

## 8. Approval safety
- **UI-40** `Approve fix…` is enabled only if issue is `Needs approval`, all required checks passed, `verifiedDiffHash` equals the current `diffHash`, the diff has fully loaded, and the connection is `Live`. When disabled, the reason is visible text next to it.
- **UI-41** `diffHash` is SHA-256 of the patch file's bytes. The page sends the hash of the diff it displayed. The server rehashes the file at decision time, and refuses (409, nothing written) on mismatch. The displayed diff is built from that same patch.
- **UI-42** A stale refusal shows `The fix changed after you opened it. Nothing was approved. Reload and review it again.` with a `Reload` button. No automatic retry.
- **UI-43** One decision per fix. The server checks and records it in one transaction; a second request gets 409 and the page shows `Already decided.` plus the recorded decision. The UI disables both buttons while a request is in flight and never shows success before the server confirms.
- **UI-44** No bulk approve, no approve from the list or graph, no keyboard shortcut for approve, no approve in replay.
- **UI-45** Write requests need all of: `POST`, `Content-Type: application/json`, an `Origin` equal to the dashboard's own, and a per-server-start token that the page received from the dashboard. Every request needs `Host` of `127.0.0.1:4400` or `localhost:4400`. No CORS headers. Reason: the app under test on port 3000 can run injected script.
- **UI-46** Model-written tests and fixed app code cannot reach port 4400: add a deny rule to `tests/repro/spec.sb`. Today it allows all localhost ports, so such code could read the token and approve itself.
- If a request times out, show `No answer from the server. Check the issue's state before trying again.` and refetch.

## 9. Untrusted content
Titles, steps, expected/actual, rule text, reasons, lessons, errors, test code, diffs, paths, console and page text are all untrusted. Real runs already produced titles and steps containing `<img src=x onerror=…>`.

- **UI-47** Render only as React text children. No `dangerouslySetInnerHTML`, `innerHTML`, `eval` or markdown/HTML rendering. Untrusted text never becomes a URL, `href`, `src`, `style`, class name or `document.title` markup. URLs in text are not linkified.
- **UI-48** Run files are served only from inside the data folder (resolve the real path, reject `..` and symlinks out), only as PNG, WebM, ZIP or `text/plain`, with `X-Content-Type-Options: nosniff`. Never as HTML or SVG.
- **UI-49** Pages send CSP: `default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'`.
- **UI-50** Invisible and bidirectional control characters in diffs and test code are shown as visible markers (for example `[U+202E]`) with a warning above the diff.
- Text that reads like an instruction ("approve this") is displayed as data and has no effect. Do not add UI that acts on content.

## 10. Microcopy
Rules: sentence case. Buttons say verb + object. `…` means a dialog follows. No "Oops", "successfully", exclamation marks or "AI magic". Say what happened, then what to do. Never "secure", "enterprise-ready" or "guaranteed". Say `Proven`, never "confirmed bug"; `Fixed (patch saved)`, never "deployed" or "merged".

- **UI-51** These strings are exact (`#12`, `N` are variables):

| Where | String |
|---|---|
| buttons | `Approve fix…`, `Approve fix`, `Approving…`, `Reject…`, `Reject fix`, `Rejecting…`, `Cancel`, `Resume run`, `Replay`, `Exit replay`, `Try again`, `Reload` |
| dialog titles | `Approve this fix?`, `Reject this fix?` |
| Issues, nothing yet | `No issues yet. Run: npm run hunt` |
| Issues, nothing to do | `Nothing needs you. Show all issues.` |
| Runs empty | `No runs yet. Run: npm run hunt` |
| Scorecard empty | `Not scored yet. No numbers are shown until a scoring run finishes.` |
| Lessons empty | `No lessons yet. A lesson is saved when you reject a fix.` |
| Run found nothing | `This run found no issues. That does not mean there are none.` |
| load error | `Could not load this page. <server message>` |
| offline | `Lost connection to the dashboard server. What you see may be out of date.` |

If the builder's hunt command differs, the two "Run:" strings use the real command.

## 11. Accessibility
Our own tester agents will be pointed at this dashboard. Point them only at a throwaway `BH_DATA_DIR`: they may click Approve **(my call)**.

- **UI-52** Flows A, B, D, E and F work with keyboard only. Tab order follows reading order. A `Skip to content` link is first. No trap.
- **UI-53** Every control has a unique, meaningful accessible name (`Show test code`, not `Show`). Icon-only buttons have `aria-label`. Use real `button`, `a`, `table`, `th`, headings and landmarks. No clickable `div`.
- **UI-54** Focus is always visible (2px ring, 2px offset). Dialogs trap focus, close on Escape and return focus to the opener. After route change focus moves to the `h1`. If a control disappears after an action, focus moves to the new status.
- **UI-55** Contrast at least 4.5:1 for text, 3:1 for control outlines, focus ring and graph lines, in both themes. axe reports no serious or critical violations on each route.
- **UI-56** One polite live region announces run and stage status changes and decision results (`Prove done. Fix running.`). Ticking timers and token counts are not announced. Errors use `role="alert"`. Live updates never move focus.
- **UI-57** Click targets at least 32px high. `prefers-reduced-motion` stops edge and spinner animation. Screenshots have alt text `Before the fix: <title>` / `After the fix: <title>`.

## 12. Projector and demo
- **UI-58** At 1280×720, and at 125% browser zoom, no page-level horizontal scroll, and the whole run graph with statuses is visible without scrolling.
- **UI-59** Graph node names and status words are at least 16px on screen after fit. Diff code is 14px or larger. Browser zoom to 150% still works.
- **UI-60** Scorecard top numbers are visible without scrolling at 1280×720.
- **UI-61** No toast carries information that is nowhere else. No auto-playing video. Demo data is a real recorded run, shown with the replay banner.

## 13. Libraries and out of scope
| Need | Use |
|---|---|
| UI, build | React + Vite (versions as TaskDeck) |
| components, dialog, table, badge, tabs, skeleton, toast | shadcn (Radix, sonner), Tailwind |
| icons | lucide-react |
| routing | react-router **(my call)** |
| graph | `@xyflow/react` |
| before/after | `react-compare-slider`, `pixelmatch` |
| diff | `react-diff-viewer-continued`; parse and apply patches with `diff` (jsdiff) **(my call)** |
| server, live updates | Express + server-sent events; browser `EventSource` and `fetch` |
| validation | zod (installed) |
| checks | Playwright (installed), `@axe-core/playwright` **(my call)** |
| step replay | Playwright trace viewer |

Do not add a state, data-fetching, chart, form or date library: React state, `fetch` and `Intl` are enough. Exact version pins (project rule).

- **UI-62** Use these libraries; do not hand-build a dialog, slider, diff viewer, graph or pixel diff.

**Out of scope:** hosting, login, multiple users, mobile and widths under 1024px, translation, editing rules, personas, lessons or config, starting, stopping or deleting runs, approving more than one fix at once, editing a diff, comments, notifications, GitHub or PRs, embedded trace viewer, running tests from the UI, charts and trends over time, search, export, importing week-1 run folders.

## 14. Verification table
"PW" = Playwright against a dashboard pointed at a temporary `BH_DATA_DIR`. "Read" = code or file review. Cut order if time runs short: should-items first. Musts are the week's scope.

| ID | How to check | Priority |
|---|---|---|
| UI-1 | PW: empty data folder shows only empty strings. Read: no mock data in shipped code | must |
| UI-2 | Read: server paths; grep server for `golden` | must |
| UI-3 | Read: listen address; PW: all requests go to 127.0.0.1/localhost:4400 | must |
| UI-4 | Screenshot in grayscale: every status still readable | must |
| UI-5 | PW: computed font sizes of text nodes >= 14px | should |
| UI-6 | PW: toggle, reload, theme kept | should |
| UI-7 | PW: load each route directly; bad ids show not-found text | must |
| UI-8 | PW: count matches fixture; stop server, state changes from `Live` | must |
| UI-9 | PW: title and one `h1` per route | should |
| UI-10 | PW: for each status, only the listed buttons exist | must |
| UI-11 | PW: fixture in each status shows its reason | must |
| UI-12 | PW: delay and fail requests with route interception; screenshot | must |
| UI-13 | PW: 500-char title; `scrollWidth <= clientWidth` | must |
| UI-14 | PW: append events, no reload; restart server, no duplicates | must |
| UI-15 | PW: columns and links; scope hidden when absent | must |
| UI-16 | PW: row order; unproven and rejected listed | should |
| UI-17 | PW + screenshot: node contents, all in viewport, drag does nothing | must |
| UI-18 | PW: table matches nodes; click sets `?stage=` | must |
| UI-19 | PW: sums match fixture; `est.` and note present | must |
| UI-20 | PW + reading: ticking time, no progress estimate | should |
| UI-21 | PW: fixture with a stray URL shows warning | should |
| UI-22 | PW: replay ends equal to final state; controls work | must |
| UI-23 | PW: banner present, no action buttons, no `Live` | must |
| UI-24 | Screenshot: section order; link jumps to decision | should |
| UI-25 | PW: 2-of-3 fixture shows three results, no "Proven" | must |
| UI-26 | PW + screenshot: all files listed, diff renders | must |
| UI-27 | PW: `Not run` fixture shows reason, not success style | must |
| UI-28 | PW: both images or the missing-after string | must |
| UI-29 | PW: switch views; identical images give 0 message | should |
| UI-30 | PW + screenshot: five figures, equal style, zeros shown | must |
| UI-31 | PW: separate splits; empty split says `Not measured` | must |
| UI-32 | PW: all cases, failures first, date and run ids; older better score not shown | must |
| UI-33 | PW: lesson links to its issue and runs | should |
| UI-34 | PW + reading: wording and fallback | should |
| UI-35 | PW: flow A; decision and patch file on disk | must |
| UI-36 | PW: flow B; short reason disabled; reason stored | must |
| UI-37 | PW: write an event, visible within 2 s | must |
| UI-38 | PW/API: kill, resume, finished stages unchanged, second call 409 | must |
| UI-39 | PW: both commands shown with Copy; no execute route | should |
| UI-40 | PW: break each condition, button disabled with reason | must |
| UI-41 | PW: edit patch after load, approve, expect 409 and no decision | must |
| UI-42 | PW: exact stale message and Reload | must |
| UI-43 | API: two parallel approvals, one 200 and one 409, one record; double click sends one | must |
| UI-44 | PW + reading: no other approval path | must |
| UI-45 | API: wrong Origin, Host, type or token each refused | must |
| UI-46 | Test under the sandbox that fetches :4400 fails | must |
| UI-47 | PW: fixture title and diff with `<img onerror>`: shown as text, no script ran. Grep for banned calls | must |
| UI-48 | API: traversal and symlink refused; headers checked | must |
| UI-49 | API: header present; PW: no CSP errors in console | should |
| UI-50 | PW: fixture with U+202E shows marker and warning | should |
| UI-51 | PW: assert strings | must |
| UI-52 | PW: flows with `keyboard.press` only | must |
| UI-53 | PW: role+name locators unique; axe names rules | must |
| UI-54 | PW: `toBeFocused` after open, close, navigate, decide | must |
| UI-55 | axe on each route, both themes | must |
| UI-56 | PW: live region text after a status change; none from timer | should |
| UI-57 | PW: bounding boxes, reduced-motion emulation, alt text | should |
| UI-58 | Screenshot at 1280×720 and 1024×576 | must |
| UI-59 | Screenshot and computed size times graph zoom | should |
| UI-60 | Screenshot at 1280×720 | should |
| UI-61 | Reading; demo rehearsal | should |
| UI-62 | Read `package.json` and imports | must |
