# Decision log

Dated choices and the reasons for them. Newest last.

---

## 2026-12-04 · Problem: audit my own portfolio site

**Chose:** an auditor for my personal photo/video portfolio app (`Photo.Portfolio.UI`).
**Why:** it is a real, repeated pain (pages change, nobody re-checks them); it mixes exact rules with
judgement; and because I can plant mistakes in copies of real pages, the right answers are known, so the
agent can be graded honestly. Pitched to the Engineering POCs as an own-problem brief.

## 2026-12-04 · Why an agent and not a single LLM call

A single call cannot measure file sizes or response times, and pasting 30+ pages of content into one
prompt invites it to skim. The agent decides which pages to open, calls exact tools (rules, network
measurement) and then applies judgement to what the tools return. A plain script could do the rules
but not the client's-eye review; an LLM alone could do the review but would guess at the rules.

## 2026-12-04 · Raw loop first (`src/raw-loop.ts`)

Wrote the loop by hand against Gemini's REST API: model call → tool call → tool result → repeat,
with `MAX_STEPS = 8`. What was tedious to hand-roll:

- **Tool schemas:** writing Gemini's own `functionDeclarations` format by hand, and a second copy of the
  argument validation. Easy to drift from the real function signatures.
- **Conversation state:** appending model turns and `functionResponse` parts in exactly the shape Gemini
  expects; one wrong field and the API rejects the turn.
- **Retries:** hand-written backoff for 429 / 5xx.
- **Tracing:** token counts and timings had to be pulled out of each raw response manually.
- **Provider lock-in:** the code is Gemini-specific; swapping models for the week 3 model-swap test
  would mean rewriting the request/response handling.

## 2026-12-04 · Framework: Mastra (TypeScript)

**Shortlist** (judged against this problem, not popularity):

| Option | For | Against |
|---|---|---|
| **Mastra** (TS) ✅ | Same language as the portfolio app, so the snapshot types mirror the app's own `types.ts`; zod schemas validate tool input; model is a `provider/model` string, so the week 3 model swap is a one-line change; `onStepFinish` gives per-step usage for the trace; built-in evals/scorers and processors (guardrails) for weeks 2-3 | Young, fast-moving API (1.x releases weekly), so versions are pinned |
| OpenAI Agents SDK (Python) | Very small API, built-in tracing | Different language from the app (types duplicated by hand); its best path is OpenAI models, and I'm on a Gemini key |
| LangGraph (JS/Python) | Explicit graph and state; strong for week 2 checkpoints | More boilerplate than this problem needs: my flow is a simple tool loop, not a graph with branches |

**Rejected OpenAI Agents SDK** because the project would be in a second language and my key is Gemini.
**Rejected LangGraph** because an explicit graph adds structure this tool loop does not need yet;
revisit if week 2 needs resumable checkpoints.
Spikes were on paper plus the raw loop, not 2-hour builds per option (time).

**Versions pinned** to releases at least two weeks old (`@mastra/core 1.84.0`, `zod 4.6.7`) to avoid
same-day releases.

## 2026-12-04 · Model: `google/gemini-2.5-flash` (free tier)

The free AI Studio key can call `gemini-2.5-flash` and `-flash-lite`; newer Gemini models return 404 on
this key. Free-tier rate limits are the main risk (live demo, week 3 volume), so: `maxRetries: 3`, a delay
between eval cases, and a recorded fallback demo. A paid key will be requested via Vinayak before week 3.

## 2026-12-04 · Safety: the agent never touches the live database

- The export (`scripts/export-snapshot.ts`) is run by me, reads credentials from the **portfolio app's**
  `.env`, borrows `firebase-admin` from the app's `node_modules`, and only issues reads.
- Only public fields are exported (allow-list). Email, uid, role and custom domain are dropped.
- This repo's `.env` contains only `GOOGLE_API_KEY`. The evaluator, which copies `.env` and runs the
  agent, therefore never holds a key that can write to Firestore.
- Reason: the Firebase Admin key bypasses security rules and can delete everything; an LLM-driven
  process should not hold it.

## 2026-12-04 · Rules are code, judgement is the model

Rule findings (R1-R11) are computed by deterministic functions and **collected by code as the tools run**,
not copied by the model into its answer. The model cannot drop or invent a rule violation. It supplies
what code can't: the client's-eye view, ranking and the fix list. Scores are split the same way:
"Rules score" is computed in code; "Client score" is the model's.

## 2026-12-04 · Final answer via a `submit_report` tool, not structured output

Mastra's `onStepFinish` (needed for the trace) is not available with `structuredOutput`, and Gemini 2.5
rejects JSON response mode combined with function calling. So the model hands in its judgement by
calling `submit_report`, whose zod schema validates the shape.

**Bug found on the first run → guard added:** the model recommended "add a poster to the Ladakh video".
No rule had flagged it: `get_page` had shown `hasPoster: false` for a YouTube embed, which can't have one.
Fixed the tool (posters only for uploaded videos), and `submit_report` now rejects any fix citing a rule
id with no matching finding on that page, telling the model why so it can resubmit.

## 2026-12-04 · Evals: a clean base + planted mistakes

- `evals/build-base.ts` copies up to 3 pages and **cleans** them until every rule passes, and records
  "good" network measurements so the suite runs offline and deterministically (only the LLM is live).
- Each golden case plants 0-2 mistakes (`evals/mutations.ts`) and lists the exact `(rule, page)` findings
  expected. Pass = every planted finding caught + no false alarms + report submitted.
- Page-scoped cases exercise the "a page just changed" use case; site-scoped ones check the agent
  doesn't stop before checking every page.
- Until the real snapshot is exported, the base comes from a hand-written synthetic stand-in
  (`evals/fixtures/synthetic.json`). Rebuild from real pages with
  `npm run evals:base -- --from data/snapshot.json`.

## 2026-12-04 · Reflection on week 1

_What Mastra made easy:_ tools are a zod schema plus a function; the same schema both validates input
and becomes Gemini's function declaration. Parallel tool calls work out of the box (Gemini checked all 3
pages in one step). Retries and step caps are options, not code. Swapping models is a string.

_What got in the way:_ the structured-output/tool-calling conflict on Gemini (worked around with a
report tool); per-step timings aren't reported directly, so model latency in the trace is derived
(step wall time minus tool time); and the API moves quickly, so I relied on the docs bundled in
`node_modules/@mastra/core/dist/docs` rather than memory.

## 2026-12-04 · Rule set expanded from 11 to 65, behind a plug-in rule framework

**Why:** I wrote my own judging rules (grammar; easy-yet-witty voice; titles and project links; aspect-ratio
mix; page length; video length/size; corrupted files; reading quality; ease of reading; time to go through)
and asked for extensive cliché checks, plus room to keep adding rules.

**How:**
- `defineRule()` in `src/rules/define.ts`; each rule declares id, category, scope (media/page/site), kind
  (code/ai), default severity, params and either a `check()` or a `rubric`. Files under `src/rules/**` are
  auto-discovered, so adding a rule is adding a file. `rules.config.json` enables/disables rules, overrides
  severity and params without code changes. `npm run rules` regenerates RULES.md from the registry, so the docs
  can't drift.
- Rejected one-big-file: adding rules would mean editing shared code and the tools each time.
- Severity gained an `info` level for style tips, so suggestions don't drown the real errors.

**Grounded in how the app renders** (read from `Photo.Portfolio.UI`): the title is the image's `alt` text (so a
missing title is also an accessibility gap); only `half` blocks use their stored aspect ratio, everything else
is a 16:9 `object-cover` frame. That's why `media.aspect-mix` uses the *displayed* frame and
`media.portrait-cropped` exists (a portrait photo in a 16:9 slot keeps ~37% of its height). `next/image`
re-encodes photos but **videos are served as uploaded**, so video file size is weighted more than image size.

**Corrupted files** are detected with one ranged GET (first 64 KB of images, 64 bytes of videos): HTTP status,
real size from `Content-Range`, magic-byte format (JPEG/PNG/WebP/GIF/AVIF/MP4/MOV/WebM, or HTML error page),
and pixel size parsed from the image header. No full downloads.

**Clichés:** a 197-phrase lexicon in 6 groups (photo/film, wedding, hype, travel, corporate, filler), each with
an optional "better" hint and a weight (weak intensifiers like "really" count half and only matter in bulk).
Ten code rules use it: one per group, density per 100 words, titles, the same phrase across 3+ pages, and the
hero/about text. An AI rule (`cliche.semantic`) catches generic phrasing the list can't know.

**Code vs AI split:** anything countable is code (exact, free, testable offline); taste is AI (grammar, voice,
story shape, title quality, reading experience, 5-second clarity, niche, page order). The AI judge is a
separate structured call per page (no tools, so Gemini's native JSON mode works), and its findings are
labelled `(AI)` in the report.

**Composite scores:** "Rules score" (penalties per finding) and "Reading & experience" (from text metrics,
clichés, titles, length, thinness, weight) are computed in code; the agent's 0-10 client score is shown beside
them, never mixed in.

## 2026-12-04 · Evals updated for the bigger rule set

- 15 → 27 golden cases (one or more per new rule). Rule ids are now descriptive (`media.title-missing`, not R1).
- New offline check `npm run test:rules`: applies every case's planted mistakes and runs the rule engine with no
  LLM. Result: 27/27 exact. If this passes but `npm run evals` fails, the problem is the agent, not a rule.
  On the first run it caught 3 test-design issues (a demo video large enough to trip the page-weight rule,
  an expectation the text didn't meet), not rule bugs; fixed in the fixture and the golden file.
- Precision counts only error/warning code findings. Info tips and AI judgements are not "false alarms";
  judge accuracy against hand labels is week 3 work.
- Evals run with the AI judge off by default (`--ai` to include): deterministic grading and fewer free-tier calls.
- Freshness rules use the snapshot's `asOf` date in fixtures so they don't drift as real time passes.

## 2026-12-04 · Trace: model latency with parallel tools

Gemini ran up to 13 tool calls in one step, so "step time minus summed tool time" went negative (shown as 0 ms).
Model latency is now step time minus the wall-clock span during which tools were running. AI-judge calls
inside tools are traced as their own model events, with tokens counted in the run totals.

## 2026-12-04 · Real data: export works, two rules recalibrated

First read-only export of my portfolio: 12 sections, 13 pages, ~26 Firestore reads. Verified the snapshot has
only public profile fields (no email/uid/role) and no `userId` on pages. (The first export attempt failed with
an unclear stack trace; the script now prints one readable line and accepts `--username`, resolving it through
the app's own `usernames` collection, or lists usernames when none is given.)

Rules-only pass on real data (`npm run audit -- --rules-only`, no LLM) first gave 89 errors / 121 warnings,
rules score 18. Inspection showed two rules were miscalibrated for a real photographer's site:
- `media.image-heavy` flagged 98 photos at 500 KB / 2 MB. Photographers upload multi-MB originals and
  `next/image` re-encodes them for visitors → raised to warn > 3 MB, error > 10 MB.
- `media.no-project` flagged 37 photos on single-client pages, where the link is implicit → now only flags
  multi-client pages, or links to a deleted client.
After: 48 errors / 59 warnings, rules score 51, and all remaining errors checked by hand are real
(28 untitled photos, 9 videos without posters, 7 pages without a story, 3 broken files incl. a 404 video).
Offline golden suite still 27/27 after the change.

Added `--rules-only`: the same tools in a fixed order with no model. Instant, free, deterministic; doubles as
the live-demo fallback if Gemini rate-limits.

## 2026-12-04 · API design for multi-user (planned for week 2)

The app serves 3 users from one Firestore. Chosen: a split. The portfolio app's Next.js route verifies the
Firebase ID token → uid, builds that user's snapshot and stores results; the auditor runs as a separate
service that receives a snapshot and returns a versioned `AuditResult`. Rejected: everything in the Next.js
app (audits outlast serverless timeouts, and it mixes bootcamp code into production); everything in the
auditor (it would need the Firebase Admin key, breaking the "agent never holds DB credentials" rule).
Details in PLAN.md.

## 2026-12-04 · API built: auditor service + portfolio-app routes; one output format

- **Output:** `AuditResult` v1.0 (zod schema in `src/result.ts`) is the single format for the CLI (`report.json`),
  the API and a future UI; `report.md` is rendered *from* it, so numbers can't disagree. Every page carries a
  status for **every** rule (pass / fail / warn / tip / n/a), so passing checks can be shown in green. Findings
  have stable ids (hash of rule + page + target) for fixed/ignored tracking across runs. Rule names were reworded
  to neutral labels ("Titles present", not "Title missing") so they read correctly in a passing list.
- **Auditor API** (`src/server.ts`, Node `http`, no new deps): `POST /audit` with a shared secret
  (constant-time compare), zod-validated body, model restricted to `google/gemini-*`, one audit at a time with a
  queue of 5 (one free-tier quota), 10 MB body cap. Tested: 401 without/with a wrong secret, 400 on a bad body,
  rules-only page audit, AI page audit of a real page in 24 s.
- **Portfolio app** (`Photo.Portfolio.UI`, branch `feature/portfolio-audit-api` cut from `origin/release`, upstream
  unset so a bare `git push` can't hit release): `POST /api/audit/site`, `POST|GET /api/audit/pages/{slug}`,
  `POST /api/audit/url`, `GET /api/audit/runs`, `GET /api/audit/runs/{runId}`. Every route requires a Firebase ID
  token (`verifyAuth`) and checks ownership with the app's existing `canEdit` (owner or superAdmin); the uid comes
  from the token, and a pasted URL is resolved to its owner, who must be the caller. The audit runs in Next's
  `after()` so the route returns `202 {runId}` immediately; results go to `portfolio_audits/{uid}/runs/{runId}`.
  Unchanged pages return the cached run (keyed on the page's `updatedAt`); 20 audits/hour/user cap.
- **Partial snapshots:** a single-page snapshot is flagged `partial`, and site-wide rules are skipped; otherwise
  "empty page"/"stale portfolio" would misfire on the pages that weren't sent.
- Firestore: queries avoid composite indexes (slug-filtered history is sorted in memory).
- Found while reading the app (not changed, out of scope): `POST /api/routes` trusts `body.userId` without
  `canEdit`, so any logged-in user could add nav items to another user's portfolio.
