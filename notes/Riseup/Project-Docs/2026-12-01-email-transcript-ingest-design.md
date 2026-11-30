---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/specs/2026-12-01-email-transcript-ingest-design.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/superpowers/specs/2026-12-01-email-transcript-ingest-design.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Standup Copilot — Automatic transcript ingest from email (design)

- **Date:** 2026-12-01 · **Status:** draft for user approval
- **Builds on:** `2026-12-01-standup-copilot-week1-design.md` (architecture, engines, tracker), `2026-12-01-demo-ui-design.md` (UI)
- **Approach chosen by the user:** A, Google APIs from the app (Gmail + Docs, OAuth).

## 1. Intent and why
Today a transcript has to be pasted or passed as a file. The user's real standups (Google Meet) already produce a **"Notes by Gemini" Google Doc** with a **Transcript tab**. Meet links that doc from a `gemini-notes@google.com` email ("Notes: “<meeting>” <date>") and attaches it to the calendar event. The user wants Standup Copilot to pick these up **automatically** and keep a tracker per standup current, without copying anything by hand. This is the user's own data, for their own use.

Observed in the user's inbox: two recurring standups ("Acme Standup" and "Globex <> Daily Standup"), about one notes email each per weekday. The email body has Gemini's summary and "Suggested next steps". The verbatim transcript is only in the linked doc's Transcript tab.

## 2. Goals / non-goals / anti-goals
- **Goals:**
  - One command (`python -m standup_copilot ingest`) and one UI button ("Fetch latest standups") that:
    1. find new Gemini notes emails;
    2. read the Transcript tab of the linked doc;
    3. run the existing agent (`ProcessTranscript`) into **that meeting's own tracker**;
    4. remember what was processed, so nothing runs twice.
  - Process **oldest first**, so day-to-day reconciliation (update/resolve) works.
  - Optional unattended scheduling via a documented macOS `launchd` job, not installed automatically.
- **Non-goals:**
  - Writing back to Gmail or Docs (no labels, replies or edits).
  - Notifications, multiple users, hosting or deployment.
  - Reading the Gemini summary instead of the transcript.
  - Other meeting tools (Read AI, Fathom).
- **Anti-goals:**
  - Any real transcript, email content, token or credentials file reaching git, the eval suite, the demo data, or committed traces.
  - One meeting's blockers being resolved by another meeting's transcript.
  - Re-processing an email and creating duplicate items.
  - An expired token or missing transcript tab crashing the run. Each must be a clear, per-meeting error, and the rest continue.
  - Broadening Google permissions beyond read-only.

## 3. Constraints
- **Clean Architecture/SOLID as in `CLAUDE.md`:**
  - Google client libraries are imported only in `data/`.
  - The domain gains abstractions and a use case, never Google types.
  - `presentation/di.py` stays the only composition root.
  - The `test_architecture.py` guard is extended to forbid `google*`/`googleapiclient` imports in domain and presentation.
- **Scopes:** read-only only, `gmail.readonly` and `documents.readonly`.
- **Credentials:**
  - The user creates a Google Cloud OAuth "Desktop app" client and downloads `credentials.json`. The path comes from env `GOOGLE_CREDENTIALS_FILE`.
  - The token is cached **outside the repo** at `~/.config/standup_copilot/google_token.json` (override: `GOOGLE_TOKEN_FILE`).
  - The first run opens the browser consent flow. Later runs refresh silently.
- **Risk:** the techjays.com Workspace admin may block unverified OAuth apps. If consent fails with an admin-policy error, the fallback is approach B (Apps Script), which needs a separate design.
- **Unchanged behaviour:** the existing SubAPI and model constraints, plus "foreground runs" (each transcript takes 10–100 s), still apply.
- **Real-data storage (all gitignored):**
  - `data_store/meetings/<meeting-slug>.db` (one tracker per meeting);
  - `data_store/ingest.db` (processed ledger);
  - traces under `traces/` (already gitignored).
- **Packages:** `google-api-python-client`, `google-auth-oauthlib` and `google-auth-httplib2`, pinned to exact versions in `requirements.txt`.

## 4. Approaches
| Option | Trade-off |
|---|---|
| **A. App talks to Gmail + Docs APIs (OAuth, read-only)** ✅ user's choice | Everything in one codebase, testable with fakes, triggered from the CLI/UI. One-time Google Cloud setup by the user; may be blocked by the Workspace admin. |
| B. Apps Script in the user's Google account saves transcripts to Drive/Sheets; app reads them | No OAuth app to approve. Two moving parts in two places, harder to test, and still needs the app to read Drive. |
| C. Manual forwarding/download | Not automatic; rejected. |

## 5. Design

### 5.1 Domain (no Google types)
- **Entity `MeetingTranscript`:**
  - `source_id: str`, the Gmail message id;
  - `meeting_title: str`;
  - `meeting_date: date`, taken from the email subject date;
  - `transcript: str`;
  - `doc_url: str`.
- **ABC `TranscriptSource`:** `fetch_new(since: date, exclude_ids: set[str]) -> list[MeetingTranscript]`, sorted by `meeting_date`, then email time.
  - A single bad item must not fail the batch. The source returns `FetchProblem(source_id, meeting_title, meeting_date, reason)` entries alongside the transcripts: `fetch_new -> FetchResult(transcripts, problems)`.
- **ABC `IngestLedger`:**
  - `processed_ids() -> set[str]`
  - `record(source_id, meeting_slug, meeting_date, status: Literal["done","failed"], detail: str) -> None`
  - `attempts(source_id) -> int`
- **Rule `meeting_slug(title: str) -> str`:** lowercase, non-alphanumerics → `-`, collapsed. For example, "Globex <> Daily Standup" → `globex-daily-standup`.
- **Use case `IngestTranscripts(source, ledger, make_run: Callable[[str], ProcessTranscript], title_filter: Callable[[str], bool], max_attempts: int = 3)`:**
  - **`execute(since: date, dry_run: bool) -> IngestReport`.**
  - **Which emails count:** already-done ids are excluded, and ids with `attempts >= max_attempts` are skipped and reported.
  - **For each transcript, oldest first:**
    - title filter false → skip, reported as `filtered`;
    - dry run → report `would process` only;
    - otherwise run `make_run(slug).execute(AgentRequest(transcript, meeting_date))`, then record `done`, or `failed` with the run error.
  - **Exceptions:** an exception on one item is recorded as `failed`, and ingest continues.
  - **Fetch problems:** each `FetchProblem` is recorded as `failed` with its reason, for example "no Transcript tab — was transcription on?".
  - **`IngestReport`:** a list of `{source_id, meeting, date, outcome: processed|failed|filtered|skipped|would_process, writes, error, trace_location}` plus counts.

### 5.2 Data
- **`GoogleCredentials`:** loads or refreshes the token, and runs `InstalledAppFlow.run_local_server` on first use. It raises a clear `GoogleAuthError` for a missing credentials file, a revoked token, or an admin block.
- **`GmailGeminiNotesSource(TranscriptSource)`:**
  1. **Find the emails:** Gmail query `from:gemini-notes@google.com subject:Notes after:<since>`.
  2. **Parse the subject:** `Notes: “<title>” <Mon D, YYYY>`, with curly or straight quotes.
  3. **Find the doc id:** the first `docs.google.com/document/d/<id>` link in the HTML body ("Open meeting notes"/"Meeting records").
  4. **Read the transcript:** call `GoogleDocsTranscriptReader.read(doc_id)`.
- **`GoogleDocsTranscriptReader`:**
  - Calls `documents.get(documentId, includeTabsContent=True)`.
  - Finds the tab whose title is "Transcript", case-insensitive, searching nested child tabs too.
  - Flattens its paragraphs to plain text, keeping speaker labels and line breaks.
  - No Transcript tab, or an empty one → a `FetchProblem` with the reason "no Transcript tab — was transcription on?". A 403 or 404 on the doc → a `FetchProblem` with "no access to the notes doc".
- **`SqliteIngestLedger(IngestLedger)`** in `data_store/ingest.db`.
- **Tracker per meeting:** `data_store/meetings/<slug>.db`, using the existing `SqliteTrackerRepository`.
- **Gmail/Docs API clients are injected** into the source and the reader, so tests use fakes. There are no network calls in tests.

### 5.3 Presentation
- **`di.build_ingest(engine_name, model, since)`** wires the credentials, source, ledger, `make_run(slug)` (fresh `ProcessTranscript` on that meeting's db) and the title filter.
- **Title filter:** default "title contains `standup`" (case-insensitive), overridable with env `INGEST_TITLE_FILTER`, a comma-separated list of substrings.
- **CLI:** `python -m standup_copilot ingest [--since YYYY-MM-DD] [--dry-run] [--engine langgraph|raw] [--model M]`.
  - **Default `--since`:** 7 days ago on the first run. After that, the latest processed `meeting_date`, so already-processed ids are still excluded by the ledger.
  - **Output:** prints the report table, one line per email.
  - **Exit codes:** 0 if nothing failed, 1 if any failed, 2 on an auth error with setup instructions.
- **CLI `tracker list --meeting <slug>`:** list a meeting's tracker. The existing `--db` keeps working.
- **UI:** a new tab **"5 · My standups"**, separate from the four demo tabs, which stay synthetic-only.
  - a **"Fetch latest standups"** button, which runs ingest with a spinner and shows the report;
  - a meeting picker → that meeting's open tracker items, with the same table helpers as tab 2;
  - an auth status line, showing "Connected as …" or the setup steps.
- **Scheduling (optional):** `docs/ingest-launchd.md` with a sample `launchd` plist that runs `ingest` every 30 minutes on weekdays, 10:00–19:00. Its log goes to `data_store/ingest.log`. It is documented only, not installed by the app.

### 5.4 Privacy safeguards
- **`.gitignore`:** already covers `data_store/` and `traces/`. Add `credentials.json`, `*token*.json` and `google_*.json` as belts-and-braces.
- **Tests and fixtures:** **synthetic** emails and docs only. No real email text is ever written into the repo.
- **Eval and demo separation:** real-meeting runs never write to `evals/` or `demo/`. The UI eval tab only reads `evals/results/`.

### 5.5 Setup guide (README section)
1. Google Cloud console → create a project.
2. Enable the Gmail API and the Google Docs API.
3. Set up the OAuth consent screen: Internal if the Workspace allows it, otherwise External plus a test user.
4. Create an OAuth client ID of type Desktop.
5. Download it to `~/.config/standup_copilot/credentials.json`, and set `GOOGLE_CREDENTIALS_FILE` if you saved it elsewhere.
6. Run `python -m standup_copilot ingest --dry-run` and complete browser consent.
7. Make sure transcription is turned on in Meet ("Take notes with Gemini" → transcript), or there is no Transcript tab.

## 5.6 Answers from the builder check
- **Sending transcripts to the model is allowed (user decision).** The user confirmed this is their own data and it may be processed. Transcripts go only to the model endpoint already configured (`OPENAI_BASE_URL`, i.e. SubAPI on the user's own Claude login). No redaction step.
- **Retries ignore `--since` (Claude's call).** Failed ids are retried by id regardless of the `after:` cutoff. `TranscriptSource` gains `fetch_ids(ids: set[str]) -> FetchResult`, and `IngestTranscripts` calls it for every `failed` id still under `max_attempts`, before fetching new mail. A later success can therefore never strand an earlier failure.
- **A missing transcript is `pending`, not a failure (Claude's call).** "No Transcript tab / empty transcript" is recorded as status `pending`, which doesn't use up an attempt, for up to 24 h after the email time. After 24 h it becomes `failed`. Pending ids are re-checked on each run like failed ones. `ingest --retry-failed` resets attempts for all `failed` ids.
- **Filtered emails are not written to the ledger (Claude's call).** The report shows only a count of filtered emails, not one line each, so changing `INGEST_TITLE_FILTER` later picks them up.
- **Meeting aliases (user decision).** "Acme Update Standup" and "Acme Standup" are the **same meeting**, so they share one tracker. An alias file `~/.config/standup_copilot/meeting_aliases.json` maps title → canonical slug. The first run creates it pre-filled with `{"Acme Update Standup": "acme-standup"}`, and the user can edit it later. Unmapped titles use the slug rule. The UI and CLI list each slug with the titles seen for it, so a split tracker is visible.

## 6. Decisions made by Claude (user can override)
- **Timing:** built on a new branch **after the Week 1 submission**, so Friday's deliverable isn't destabilised.
- **One tracker per meeting,** keyed by the title slug.
- **Default title filter** "standup".
- **First run** backfills 7 days.
- **Failed items retry** on the next run, up to 3 attempts.
- **Token stored outside the repo,** at `~/.config/standup_copilot/`.
- **UI:** the real-data tab is separate from the synthetic demo tabs.
- **Scheduling:** documented `launchd` only, not auto-installed.
- **Input:** the transcript only, not the Gemini summary.

## 7. Left to the builder
- Exact Docs-to-text flattening details, such as handling timestamps and speaker formatting.
- Gmail paging size.
- The report table layout.
- UI widget layout inside tab 5.
