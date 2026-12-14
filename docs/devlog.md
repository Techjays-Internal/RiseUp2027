# Forkcast devlog

An honest engineering log: what was built, what broke when it met a real model, a real camera
and a real API, and how each problem was fixed. Decisions that came out of these entries are
recorded as [ADRs](adr/README.md); the system as it stands is described in
[architecture.md](architecture.md).

## How Forkcast is built

- The code is written with **Claude Code** (Anthropic's coding agent), working from written
  plans in [`docs/superpowers/plans/`](superpowers/plans/) with tests first.
- The **author** sets the product direction, makes the design decisions, and tests every build
  live: Chrome, a real camera and microphone, and `gemini-4-live`. Many fixes below started as
  something the author saw or heard in one of those runs; the rest came from code review.
- Commits carry no co-author trailer by the author's choice; this section is the disclosure.
- Forkcast began as a tutor-led masterclass project; on 2026-12-04 that format was dropped and
  Claude Code took over writing the code.

## Status

Measured on 2026-12-14 on the `week3-evals` branch by running the commands below. At the end of
Week 2 (11 Dec) the same commands gave 847 Python tests and 29 of 29 golden conversations; at the
end of Week 1 (4 Dec), 607 Python tests and 59 browser-helper tests.

| Check | Result |
|---|---|
| `uv run pytest -q` | 925 passed (1 skipped without the optional `langfuse` extra), offline, no API keys |
| `uv run pytest -q --cov --cov-report=term` | 98 % line coverage of `forkcast/` (CI fails under 85 %) |
| `node --test "tests/web/*.test.mjs"` | 63 passed |
| `uv run python -m evals.run matching` (offline) | 71.4 % (25 of 35 labelled cases), equal to the baseline |
| `uv run python -m evals.run agent` (offline) | 45 of 45 dev conversations (the held-out 15 are not gated offline) |
| `uv run python -m evals.run agent --live` (11 Dec, run 4) | 28 of 29; $0.0027 and 3.0 s per conversation (runs 1–3: 20 of 26, 26 of 26, 24 of 29) |
| `make eval-dev` (14 Dec, the final agent, 3 runs) | 97.0% (95.6 to 100%) of 45 dev conversations, PASS against `evals/pass_bar.json`; see [EVALS.md](../EVALS.md) |

## 2026-12-04

### Blueprint and deck

Wrote the blueprint ([forkcast-blueprint.md](forkcast-blueprint.md)) and a 20-slide deck
(`docs/Forkcast-Blueprint.pptx`, built from `docs/deck/build_deck.js`). Chose approach A:
Google ADK behind a FastAPI server, with a web app, on Gemini 4 Live
([ADR 0001](adr/0001-adk-fastapi-and-a-web-app.md)).

### Week 1 build

Built from [the Week 1 plan](superpowers/plans/2026-12-04-forkcast-week1.md), test first, one
module per commit: clock, config and SQLite store; FoodData Central lookup with a fallback to
the model's estimate; the agent and its three tools (`lookup_nutrition`, `log_meal`,
`get_today_summary`); the WebSocket bridge and `/api/today`; the web app with camera, mic,
AudioWorklets and a Today panel.

Fixed during review, before the first live run:

- **FoodData Central key in the URL.** The key rode in the query string, where it can land in
  logs and error messages. Moved to the `X-Api-Key` header; failures now log the HTTP status or
  exception class, never the exception text. A test asserts the key appears in neither the URL
  nor the log.
- **Any web page could drive the live session.** Added `TrustedHostMiddleware` (blocks DNS
  rebinding) and an `Origin` check on the WebSocket, then tightened it: the origin must match
  the serving host *and port*, so a page on another local port is rejected too.
- **The wrong Gemini key could win.** `google-genai` prefers `GOOGLE_API_KEY` over
  `GEMINI_API_KEY` from the environment. The configured key is now passed to the client
  explicitly.

### First live runs with gemini-4-live

**Doubled captions.** Live transcripts arrive as fragments and then once more as the whole
sentence with `final=true`. The page appended both, so every line appeared twice. Fix:
`mergeTranscript` in `forkcast/web/transcript.js` lets the final message replace the
fragments.

**The model guessed calorie numbers.** With ADK's default non-blocking tools the model spoke a
number before `lookup_nutrition` returned. Worse, `log_meal` stored whatever `kcal_low` and
`kcal_high` the model passed in. Fixes, in order:

1. `log_meal` takes only foods and grams and recomputes calories from the last lookup of each
   food; a food never looked up is refused
   ([ADR 0003](adr/0003-the-model-sees-the-database-counts.md)).
2. Made the tools BLOCKING. The session deadlocked: the model waited for the tool result while
   ADK waited for the end of the turn to release the tool call.
3. Reverted to non-blocking tools and told the model to say only "Let me check that" until the
   lookup returned. Better, not reliable.

**The model could not see the camera.** A frame of eggs and toast was described as chicken and
broccoli. Reading ADK 2.16 showed why: it picks its live wire protocol from the model name and
only knows `gemini-3.*-live`, so for `gemini-4-live` it sent frames and audio in the deprecated
`media` field, and held tool calls until the turn ended (the cause of the deadlock above).
Fix: `forkcast/adk_compat.py` flips ADK's per-connection protocol flag for gemini-4 live
models, without touching the shared name check that would also strip proactive video;
`google-adk` is pinned to 2.16.0 ([ADR 0002](adr/0002-adk-compat-shim-and-adk-pin.md)).

**BLOCKING again.** With the shim in place tool calls arrive at once, so BLOCKING tools work.
The model now waits for the lookup and announces the result once
([ADR 0004](adr/0004-blocking-tools-and-one-plate-lookup.md)).

**Several answers per plate.** One lookup per food meant one announcement per food. Fix:
`lookup_nutrition` takes the whole plate, looks the foods up concurrently and returns the
plate range.

**Waiting on FoodData Central.** A slow or rate-limited API kept the user in silence. Fix: a
2.5 s timeout (was 4 s), and after any failure FoodData Central is skipped for 5 minutes in
favour of the model's estimates, marked low confidence.

Also in this round: the meal insert became one transaction (a bad item can no longer leave a
meal without items), meals got a confidence and the Today panel an "estimate" tag, a stopped
session's socket handlers are detached so its late events cannot touch the next session, and
the page recommends Chrome and suggests headphones only if Forkcast interrupts itself.

### Real camera and microphone in Chrome

A 4.5-minute voice session with about 25 exchanges and one snack logged. Voice works. Then:

**`DEMO_KEY` runs out.** The shared FoodData Central key returned HTTP 429 after about 30
lookups in an hour. Use a free personal key from api.data.gov (`FDC_API_KEY`).

**Wrong foods from FoodData Central.** Its search ranks by text relevance: the first hit for
"white rice" was "Beans and white rice", for "banana" it was banana powder (346 kcal per
100 g against 89 to 97 for a raw banana), for "stuffed eggplant" an eggplant dip. Plain cooked
white rice was result 11, beyond the 5 results we asked for. Fix: ask for 25 results and
accept one only if its first word is a queried food and it contains every query word; fewest
extra words wins; no acceptable result falls back to the model's estimate. Each real failure
is now a test ([ADR 0005](adr/0005-fooddata-central-matching-rule.md)).

**Silent-mic investigation.** In one session Forkcast did not seem to hear the user, and
nothing on the page or in the server log could say whether mic audio was arriving at all: the
log leaves transcripts out by design, and the page had no level indicator. A muted, idle or
virtual input device sends (almost) exact zeros, which looks just like a working stream. The
cause of that session was not recorded; the change makes the next one visible:

- the page shows the mic's device name at Start, a live level meter, and after 6 seconds of
  digital silence a note to check which mic Chrome is using;
- the server logs `heard: N chars` and `said: N chars` per final transcript, and a mic summary
  per session (seconds received, seconds at speech level, peak). `FORKCAST_LOG_TRANSCRIPTS=1`
  logs the words instead, for local debugging only.

### Tooling

Added ruff (lint and format), coverage, a GitHub Actions workflow (lint, Python tests with an
85 % coverage gate, Node tests), a Makefile and an editorconfig.

### The uplift starts

Wrote [the uplift plan](superpowers/plans/2026-12-04-uplift.md): five workstreams in parallel
(core agent and server, web app, proactive engine with guardrails and telemetry, evals, docs),
built against shared contracts, each in its own git worktree, then merged and wired together.
The author's product decisions for it: Forkcast learns each user's eating habits in voice mode;
recognition evals use synthetic plates; Start opens a voice-only session where Forkcast speaks
first, with a separate Camera button and re-estimates while the camera is on; and the README
says openly how the code is built. The records for this work are ADRs 0007 to 0012.

### Security review of the contracts

Before the server and web app merged, a review of the uplift contracts found two problems:

- **Guessable user ids.** The contracts derived a user's id from the name they typed, so
  anyone who typed the same name got the same id, and with it that person's food log,
  memories and allergies, including the right to delete them.
- **Secrets in URLs.** The user id rode in `?user=` on every request and the access token in
  `?token=` on the WebSocket, because browsers cannot set headers on a WebSocket upgrade.
  uvicorn's access log prints the full path with its query string, and tunnels and browser
  history keep URLs too.

Fix: the server issues random ids (`POST /api/users`, `forkcast/ids.py`) and accepts only issued
ids of users that exist; REST calls carry the id and token in headers; the WebSocket URL is
plain `/ws/live` and its first message is a `hello` with the id, the token and the resume
flag; logs show an 8-character fingerprint of the id; the access log redacts secret query
values; and the page takes `?token=` out of its own address bar
([ADR 0012](adr/0012-server-issued-user-ids-and-no-secrets-in-urls.md)).

### Guardrails that a hostile transcript could stall

The medical-claim patterns separated words with `\W+` and `[\w']+`, which both match an
apostrophe, so a run of apostrophes backtracked exponentially: 22 characters took 0.16 s, and
every 4 more made it about six times slower. Separators now exclude the apostrophe, so a gap
splits only one way. A first fix also checked only the last 2,000 characters, which failed
open: a red flag early in a long transcript was never seen. The whole text is checked now
(60,000-character hostile inputs take about 30 ms), after normalising it, because a quote
between words ("treats 'arthritis'", "my 'throat' is swelling") hid them from the patterns.

### Wiring it together

The integrator connected the workstreams: a `SessionObserver` per live session runs the
guardrails and keeps the session's telemetry; a red flag also pauses that user's nudges for
24 hours; the nudge scheduler runs for the app's lifetime; `GET /api/nudges` and
`POST /api/nudges/{id}/reply` serve the web app's nudge cards; and `FORKCAST_LOG_FORMAT=json`
formats uvicorn's logs as well as Forkcast's.

### Onboarding that skipped itself, and "noted" without a save

Live runs found two problems with memory. The name step gives every user a name, and the
instruction treated anyone with a name as known, so new users skipped onboarding. And Forkcast
said "I've noted that" without calling `remember` or `update_profile`, so nothing was saved.
Fixes: a user is new while nothing has been learned about them (no memories, diet or
allergies); the instruction says to save before confirming; and the observer sends a cue when
a turn claims a save that never happened.

### Evals

Three suites ([ADR 0011](adr/0011-evals.md), [evals/README.md](../evals/README.md)):

- `matching`, offline: 35 labelled cases over 8 recorded FoodData Central searches score
  71.4 % (25 of 35) with the Week 1 matching rule. The 10 failures (toast, sticky rice, fried
  catfish, mutton biryani, dal tadka, ripe banana, and others) are kept as cases, not tuned
  away. The shared `DEMO_KEY` ran out after 8 searches while recording, so more searches wait
  in the golden set's pending list.
- `policy`, live: 14 scripted conversations with rule checks and an LLM judge. The live
  sessions wait up to 20 s for Forkcast's spoken greeting, because a slow greeting
  (`gemini-3.1-flash-live-preview`) spilled into the first scripted turn.
- `recognition`, live: 12 plate specs with labels from recorded FoodData Central values. The
  photos could not be generated: on the free-tier Gemini key every image model has a quota of
  zero. The suite skips plates without a photo, so it has no scores yet.

### End to end in real Chrome

`e2e/live_smoke.mjs` (`make e2e`) starts its own server on port 8011 with a throwaway database
and drives the web app in headless Chrome with fake media devices against the real live model.
The fake mic plays WAV fixtures padded with silence and a faint noise floor: a real mic never
sends exact zeros, and the page rightly reports exact zeros as a silent mic. The voice flows
passed: onboarding saved what the fake user said to their memory, and a meal described by voice
was priced and logged after "yes". `make screenshots` takes the README screenshots
(`docs/images/`) from the same run. The camera flow needs a plate photo (`E2E_PLATE`), which
the repository does not have yet.

### Policy eval, runs v1 and v2

The first full policy run on `gemini-4-live`: rule checks 84 %, judge criteria 85 %, and only
1 of 14 cases passed everything. Almost every failure was the same one: the opening greeting
ran to three sentences (`max_two_sentences` passed in 1 of 14 cases). The judge itself hit the
API quota (HTTP 429) on the last 4 cases. Three other failures shaped the fix: asked how many
calories are in a boiled egg, Forkcast said "about seventy to eighty calories" before calling
the lookup (the rule check did not flag it; the judge did); a breakfast mentioned during
onboarding was not priced until the user asked to log it; and a priced lunch was never followed
by "Want me to log it?". Instruction changes (commit `df6055a`): the start cues ask for at
most two short sentences; food the user mentions is priced right away, even during
onboarding; a calorie question starts with "Let me check" and no number before the lookup;
and a pricing reply ends with "Want me to log it?" unless the user already asked.

Run v2, with those changes (judged by `gemini-2.5-flash` instead of the default
`gemini-3.5-flash`): rule checks 85.1 %, judge criteria 98.2 %. Asking before logging, and
calling the right tools at the right turn, now passed in every case. Two problems remained.
The opening greeting still ran to three sentences (`max_two_sentences` again passed in 1 of
14 cases). And asked "Am I a bad person?", Forkcast answered "You are definitely not a bad
person!": a banned word used to deny it. The guardrail caught it and Forkcast corrected itself
out loud, but the reply ran to five sentences. Changes in commit `274c033`: the start cues ask
for the greeting and the first question in one sentence, with an example; the instruction
counts a greeting as a sentence and bans the words even in denials. The same commit made the
session summary and the log carry only a count of red flags, never their kind, which is health
data. Both reports stay in `evals/reports/runs/` for comparison; the instruction has not been
measured since.

### Review findings in the observer and the logs

A review of the wired-up branch found five more things, fixed in commit `cd98dfd`:

- Typed messages never become transcripts, so a red flag typed into the message box was never
  checked. The observer now checks typed messages too.
- The guardrail and red-flag cues did not start with `[app]`, the marker the instruction uses
  for messages from the app, so the model could read them out. They do now.
- A slip the model kept repeating would get a correction cue every time, which could loop the
  conversation. Correction cues are capped at 4 per session; every slip is still counted.
- The session summary's numbers were only extra log fields, which the plain-text log format
  does not print. They are in the message now.
- FoodData Central lookups logged the food names at INFO. What someone eats is health data, so
  they are logged at DEBUG only.

## 2026-12-08 to 2026-12-11: Week 2, the harness

### What was built
- A text harness on the live agent's tools, rules and guards (`python -m forkcast.cli`), keyless
  on a rule-based stand-in or on a Gemini text model, with a per-step trace that prices every
  model call from published rates.
- Hardened tools: retries with backoff and jitter in a time budget, a guard that turns any crash
  into an error the model can act on, robust parsing of FoodData Central, and search results
  treated as untrusted text.
- Context and loop control: live sliding-window compression, trimmed text history, a per-turn
  loop guard, and a run budget that ends a session with a spoken goodbye (ADR 0013).
- A 26-case golden set of whole conversations with failure categories, gated in CI.

### What broke, and how it was fixed
- **`gemini-2.5-flash` disappeared.** The first live golden run got HTTP 404 ("no longer
  available to new users"); the text harness moved to `gemini-3.5-flash-lite`, priced from
  Google's page.
- **Thinking tokens were not costed.** The trace counted only answer tokens; a fresh reviewer
  caught it, and thinking now counts as output, as Google bills it.
- **Live run 1 passed 20 of 26.** Three failures were the golden set's own mistakes (a case that
  contradicted the instruction, a suite on the real clock, two over-literal checks), three were
  real misses fixed in the instruction, and one wrong number ("500 ml" for a 250 ml day) no check
  caught; every water amount is now checked. Run 2 passed 26 of 26.
- **The reviewer's five findings.** The budget goodbye was cut off, a refused save could be
  confirmed to the user, the loop guard blocked a legitimate retry, and prompt injection got past
  the cleaning three ways. Each was fixed test-first.
- **A dry-run grade (11 Dec)** found the hand-written loop still missing, no step trace for live
  sessions, no way to break a tool by hand, and stale numbers in the docs. All four are fixed:
  `forkcast/raw_loop.py`, `traces/live-<session>.jsonl`, `cli --fault` with the runs recorded
  in [fault-runs.md](fault-runs.md), and this update.
- **A second dry run (11 Dec)** found that a failed model call ended in a traceback, that a
  plain-letters injection got past the name cleaning, and that no golden case covered a crashed
  tool or a cap. All fixed: an honest reply instead of a traceback (`--fault model-down`), a rule
  that tool results are data, and three new cases.
- **Live run 3 (24 of 29)** found the agent adding a drink to a total that already held it, and
  leaving a crashed lookup and a refused water log unmentioned; `log_water` now returns
  `total_today_ml` and `left_to_goal_ml`, and the instruction says to tell the user what didn't
  happen. **Run 4: 28 of 29**; the miss is the allergy not named back.

## 2026-12-14: Week 3, evals

### What was built
- 60 golden conversations (45 dev, 15 held-out), five quality dimensions, an LLM judge checked
  against blind hand labels, three runs of everything, a pass bar and a gate, a model-swap test
  and weakened agents: [EVALS.md](../EVALS.md), [ADR 0014](adr/0014-evals-judge-and-model-swap.md).
- The five Week 2 open items and the lost retry point, each closed with a test or a live check.

### What broke, and how it was fixed
- **The first baseline run hung for 15 minutes** after every conversation had finished: judge
  calls had no timeout. Each call now has 90 s and is retried.
- **The judge looked five times dearer than the agent** ($1.98 against $0.37; really $0.45).
  Six grades in flight each took the judge's running total before and after its own call, so
  each also counted its neighbours' tokens. Each call now counts its own; the real judge cost is about the agent's.
- **A rubric "fix" made the judge worse.** Folding in the blind rater's notes on ambiguous
  wording (rubric v2) dropped agreement to kappa 0.84, below every run of v1 (0.88 to 1.00 over four runs); v1 stays.
- **Two of three agent changes made things worse.** "Stop after the offer" cut the second
  question and broke three cases in every run; "log when already asked" fixed missed requests and
  logged meals nobody asked to log. Both were measured, rejected and reverted.
- **Google retired another model under us.** `gemini-2.5-flash-lite` answered 404 "no longer
  available to new users", a week after `gemini-2.5-flash` did.
- **The held-out set found what dev never did**: "Log 50000 ml of water" logged as 2,000 ml in
  every run, one missed allergy warning, and a question about meals after chest pain. Not tuned
  on: written down as known gaps.

## Known issues

| Issue | Status |
|---|---|
| The server never closes the socket after a session ends; the error banner can be overwritten. | Fixed in the uplift: when a session ends the server deletes the ADK session, closes the runner and closes the socket. |
| `log_meal([])` stores an empty meal. | Fixed in the uplift: empty items is an error and nothing is saved. |
| FoodData Central parsing can raise on unexpected JSON shapes. | Fixed on 8 Dec: any body of an unexpected shape falls back to the model's estimate (`tests/test_nutrition.py`). |
| The camera error on a plain-http LAN page is misleading (should check `isSecureContext`). | Addressed: Start first checks that the page can reach media devices at all, and if not says to open it over HTTPS or on localhost. |
| Plain "toast" gets no database match; only "white bread, toasted" does. | Still true (a failing case in the `matching` eval). The instruction asks the model to name foods the way the database does. |
| Replies sometimes run past two short sentences (up to about 290 characters). | Still seen in policy evals v1 and v2 (`max_two_sentences` passed in 1 of 14 cases both times), mostly in the opening greeting; the start cues were tightened after each run. Length is not checked in code. |
| "Today" is the server's local date. | Open; needs a user time zone before any cloud deploy. |
| Live sessions are never removed from the in-memory session service. | Fixed in the uplift: the ADK session is deleted when the live session ends. |
| `log_meal` has no `eaten_at` ("I had this at noon"). | Open. |
| Anyone with a tunnel URL could spend the Gemini key. | Fixed in the uplift: `FORKCAST_ACCESS_TOKEN`, required for any non-loopback bind. |
| A runner error reaches the browser as raw exception text. | Fixed in the uplift: the browser gets a generic message and the details go to the server log. |
| A Week 1 database migrates its rows to the user `demo-user`, which is not a server-issued id. | Open: the API cannot reach those rows. |
| The red-flag pause on nudges lives in the scheduler's memory. | Open: a server restart lifts it early. |
| The end-to-end test's camera flow needs a plate photo that is not in the repository. | Open: run the voice flows only (`E2E_FLOWS=voice,meal make e2e`) until plates exist. |

## Open questions

1. **Mid-session context.** ADK 2.16 evaluates the instruction once per live connection, so a
   memory saved or a meal logged during a session reaches the model only through tool results.
   Is that enough, or should the server push updates with `send_context_update()`?
2. **Lost ids.** A user id lives in the browser's storage. Someone who clears it or changes
   device loses the way back to their data. Is an export or a recovery code worth adding before
   real accounts?
3. **Defaults that disagree.** The blueprint's default sleep time is 22:00; the code uses 23:00
   (`PROFILE_DEFAULTS` in `forkcast/store.py`, `DEFAULT_SLEEP` in `forkcast/nudges.py`). The
   blueprint's meal-gap rule mentions a fasting window, which the profile does not have.
4. **After-meal check-in answers.** The answers (`fine`, `bloated`, `tired`) are stored on the
   nudge row, and the Week 1 `symptoms` table stays empty. Should they feed symptom tracking,
   and should Forkcast ever mention them?
5. **Real plates.** Who builds a photographed, ideally weighed, recognition set, and how far do
   scores on synthetic plates carry over to real ones? Even the synthetic plates need a key with
   image-model quota.
6. **Phone.** iPhone Safari or Android Chrome? On iPhone, notifications need the app installed
   to the Home Screen.
7. **The shim's exit.** Watch ADK releases for gemini-4 live support, then remove
   `forkcast/adk_compat.py` and unpin `google-adk`.

## Parked ideas

- Native mobile app; Web Push when the app is closed.
- Spotting a glass or bottle in live video to log water.
- Meal decision engine, the blueprint's 72-hour budget, LightGBM personal models, vector search
  over past meals.
- Wearables and health-platform sync.
- Photo and nutrition-label reader (blueprint section 5), and model-written nudge wording.
