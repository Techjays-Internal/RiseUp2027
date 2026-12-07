---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/plans/2026-12-01-email-transcript-ingest.md"
updated: 2026-12-11
---

> [!info] Mirrored from `docs/superpowers/plans/2026-12-01-email-transcript-ingest.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Email Transcript Ingest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Standup Copilot automatically finds the user's Gemini notes emails, reads the Transcript tab of each linked "Notes by Gemini" Google Doc, and runs the existing agent into a per-meeting tracker. It is triggered by `python -m standup_copilot ingest` or a UI button.

**Architecture:** Same Clean Architecture layers.
- **Domain** gains `MeetingTranscript`/`FetchProblem`/`FetchResult` entities, `TranscriptSource` and `IngestLedger` ABCs, a `meeting_slug`/alias rule, and the `IngestTranscripts` use case.
- **Data** gains the Google adapters (credentials, Gmail source, Docs transcript reader) with **injected API service objects**, plus SQLite and in-memory ledgers.
- **Presentation** wires everything in `di.build_ingest`, adds the `ingest` CLI command, and adds a fifth UI tab.

**Tech Stack:** Python 3.13, `google-api-python-client==2.201.0`, `google-auth-oauthlib==1.4.1`, `google-auth-httplib2==0.4.3`, plus the existing stack: LangGraph engine, SQLite, Streamlit 1.66.1, pytest.

**Spec:** `docs/superpowers/specs/2026-12-01-email-transcript-ingest-design.md` (approved by the user; §5.6 has the builder-check answers)

**Branch:** create `email-ingest` from the tip of `week1-stages-0-2`. Never commit to `week1-stages-0-2` or `main` from this plan.

## Global Constraints

- **Layering:**
  - `google*`/`googleapiclient`/`google_auth_oauthlib` are imported **only** under `standup_copilot/data/`. `tests/test_architecture.py` is extended to forbid them in domain and presentation.
  - The domain holds no Google types.
  - Only `presentation/di.py` builds data classes.
- **SOLID:** ABCs, constructor injection, one responsibility per class. Every `IngestLedger` implementation passes a shared contract suite.
- **Scopes, read-only only:**
  - `https://www.googleapis.com/auth/gmail.readonly`
  - `https://www.googleapis.com/auth/documents.readonly`
- **Credentials:** `GOOGLE_CREDENTIALS_FILE` (default `~/.config/standup_copilot/credentials.json`).
- **Token:** `GOOGLE_TOKEN_FILE` (default `~/.config/standup_copilot/google_token.json`). It never goes inside the repo.
- **Aliases:** `~/.config/standup_copilot/meeting_aliases.json`. If missing, it is created on first `build_ingest` with `{"Acme Update Standup": "acme-standup"}`.
- **Real-data paths (all gitignored):** `data_store/meetings/<slug>.db`, `data_store/ingest.db`, `traces/`.
- **No real email or transcript text anywhere in the repo.** Test fixtures are synthetic: Larkspur, fictional first names, `example.com` addresses. `.gitignore` adds `credentials.json`, `*token*.json`, `google_*.json`.
- **Gmail query:** `from:gemini-notes@google.com subject:Notes after:<YYYY/MM/DD>`.
- **Subject format:** `Notes: “<title>” <Mon D, YYYY>`, with curly or straight double quotes.
- **Doc link:** the first `https://docs.google.com/document/d/<id>` in the HTML body.
- **Transcript tab:** the tab titled `Transcript` (case-insensitive), searched recursively in `childTabs`, via `documents().get(documentId=…, includeTabsContent=True)`.
- **Retries and pending:**
  - `max_attempts=3`.
  - A missing or empty transcript is `pending` (doesn't count as an attempt) for 24 h after the email time, then becomes `failed`.
  - Failed and pending ids are re-fetched by id regardless of `since`.
  - `--retry-failed` resets attempts for `failed` ids.
- **Title filter:** default substring `standup` (case-insensitive). Env `INGEST_TITLE_FILTER` = comma-separated substrings. Filtered emails are **not** written to the ledger; the report shows only their count.
- **Order:** process oldest first, by meeting date then email time.
- **Since:** default `--since` is 7 days ago on an empty ledger, otherwise the latest `done` meeting date.
- **Live calls:**
  - Model runs are foreground only (10–100 s each). SubAPI is at 127.0.0.1:8787; never restart it.
  - **No live Google calls until the user has finished the OAuth setup** (Task 6 stops for it).
- **Tooling:** only `.venv/bin/*`, and every heredoc delimiter quoted (`<<'EOF'`).

## Review Focus

1. A Gemini email arrives before its Transcript tab is filled → recorded as `pending`, retried on the next run, and processed once it appears. No attempt is burned (Task 2).
2. An earlier email fails and a later one succeeds → the earlier one is still retried on the next run, even though the default `since` moved past it (Task 2).
3. A token is expired or revoked, or the admin blocks the consent → the CLI exits 2 with setup instructions and no traceback, and the UI shows the setup steps (Task 5).
4. A doc with nested tabs, or a Transcript tab containing tables or empty paragraphs → plain text with speaker lines preserved and no crash (Task 4).
5. Two meetings on the same day → each goes to its own tracker. Blockers never cross meetings (Task 2, via slug routing).

---

## File Structure

```text
standup_copilot/
  domain/
    entities/meeting_transcript.py        # MeetingTranscript, FetchProblem, FetchResult
    entities/ingest_report.py             # IngestOutcome (Literal), IngestLine, IngestReport
    rules/meetings.py                     # meeting_slug(), resolve_meeting()
    repositories/transcript_source.py     # TranscriptSource ABC
    repositories/ingest_ledger.py         # IngestLedger ABC, LedgerEntry
    usecases/ingest_transcripts.py        # IngestTranscripts
  data/
    google/credentials.py                 # load_google_credentials(), GoogleAuthError
    google/docs_transcript_reader.py      # GoogleDocsTranscriptReader
    google/gmail_gemini_source.py         # GmailGeminiNotesSource(TranscriptSource)
    repositories/sqlite_ingest_ledger.py  # SqliteIngestLedger
    repositories/in_memory_ingest_ledger.py
  presentation/
    di.py (modify)  cli.py (modify)  web.py (modify)  web_helpers.py (modify)
    meeting_aliases.py                    # load_or_create_aliases(path) -> dict
tests/
  contracts/ingest_ledger_contract.py
  domain/test_meetings.py  test_ingest_transcripts.py  test_meeting_transcript.py
  data/test_sqlite_ingest_ledger.py  test_in_memory_ingest_ledger.py
  data/test_docs_transcript_reader.py  test_gmail_gemini_source.py  test_google_credentials.py
  data/fakes_google.py                    # FakeGmailService, FakeDocsService (synthetic)
  presentation/test_cli_ingest.py  test_meeting_aliases.py  test_web_ingest_tab.py
docs/ingest-launchd.md
```

---

### Task 1: Domain entities, rules, ABCs

**Files:** Create the domain files listed above (except the use case), plus `tests/domain/test_meetings.py` and `tests/domain/test_meeting_transcript.py`.

**Interfaces (produces):**
- `MeetingTranscript(BaseModel, frozen)`: `source_id: str`, `meeting_title: str`, `meeting_date: date`, `email_time: datetime` (UTC, aware), `transcript: str` (non-empty), `doc_url: str`.
- `FetchProblem(BaseModel, frozen)`: `source_id: str`, `meeting_title: str`, `meeting_date: date | None`, `email_time: datetime | None`, `kind: Literal["no_transcript","no_access","unparseable"]`, `reason: str`.
- `FetchResult(BaseModel)`: `transcripts: list[MeetingTranscript] = []`, `problems: list[FetchProblem] = []`. The source never filters by title; the use case does.
- `meeting_slug(title: str) -> str`: lowercase; runs of non-`[a-z0-9]` become `-`; strip leading and trailing `-`.
- `resolve_meeting(title: str, aliases: dict[str, str]) -> str`: an exact title match in `aliases` returns the mapped slug; otherwise `meeting_slug(title)`. Alias keys are matched case-insensitively.
- `TranscriptSource(ABC)`:
  - `fetch_new(since: date, exclude_ids: set[str]) -> FetchResult`
  - `fetch_ids(ids: set[str]) -> FetchResult`
  - Both return transcripts sorted by `(meeting_date, email_time)`.
- `LedgerEntry` (frozen dataclass): `source_id`, `meeting_slug`, `meeting_date: date | None`, `email_time: datetime | None`, `status: Literal["done","failed","pending"]`, `attempts: int`, `detail: str`.
- `IngestLedger(ABC)`:
  - `get(source_id) -> LedgerEntry | None`
  - `record(source_id, meeting_slug, meeting_date, email_time, status, detail, count_attempt: bool) -> None` (upsert; `attempts += 1` only when `count_attempt`)
  - `done_ids() -> set[str]`
  - `retry_candidates(max_attempts: int) -> list[LedgerEntry]` (status `failed` with `attempts < max_attempts`, or `pending`)
  - `reset_failed() -> int`
  - `latest_done_date() -> date | None`
- `IngestOutcome = Literal["processed","failed","pending","skipped","would_process"]`
- `IngestLine` (dataclass): `source_id, meeting_slug, meeting_title, meeting_date, outcome: IngestOutcome, writes: dict, error: str | None, trace_location: str | None`
- `IngestReport` (dataclass): `lines: list[IngestLine]`, `filtered: int`, plus properties `processed/failed/pending/skipped` (counts).

- [ ] **Step 1: Failing tests:**
  - `test_meeting_slug` parametrised:
    - `"Globex <> Daily Standup"→"globex-daily-standup"`
    - `"Acme Standup"→"acme-standup"`
    - `"  Weird--Title!! "→"weird-title"`
  - `test_resolve_meeting_alias_case_insensitive`: `{"Acme Update Standup": "acme-standup"}` with title `"acme update standup"` → `"acme-standup"`
  - `test_resolve_meeting_falls_back_to_slug`
  - `test_meeting_transcript_rejects_empty_transcript`
  - `test_meeting_transcript_requires_aware_email_time`
  - `test_ingest_report_counts`
- [ ] **Step 2:** `git switch -c email-ingest week1-stages-0-2`, then run `.venv/bin/pytest tests/domain/test_meetings.py tests/domain/test_meeting_transcript.py -v`. Expected: FAIL (import errors).
- [ ] **Step 3:** Implement. Domain imports only stdlib and pydantic.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: all pass, architecture guard included.
- [ ] **Step 5: Commit** `feat(domain): meeting transcript entities, slug/alias rules, ingest ports`

### Task 2: `IngestTranscripts` use case + ledgers (contract)

**Files:** Create `domain/usecases/ingest_transcripts.py`, `data/repositories/in_memory_ingest_ledger.py`, `data/repositories/sqlite_ingest_ledger.py`, `tests/contracts/ingest_ledger_contract.py`, `tests/data/test_in_memory_ingest_ledger.py`, `tests/data/test_sqlite_ingest_ledger.py`, `tests/domain/test_ingest_transcripts.py`.

**Interfaces:**
- Consumes: Task 1, plus `ProcessTranscript.execute(AgentRequest) -> RunResult` (existing) and `AgentRequest(transcript, meeting_date)`.
- Produces:
  - `IngestTranscripts(source: TranscriptSource, ledger: IngestLedger, make_run: Callable[[str], ProcessTranscript], resolve: Callable[[str], str], title_filter: Callable[[str], bool], clock: Callable[[], datetime], max_attempts: int = 3, pending_window: timedelta = timedelta(hours=24))`
  - `execute(since: date | None, dry_run: bool = False, retry_failed: bool = False) -> IngestReport`
  - `SqliteIngestLedger(path: Path)` and `InMemoryIngestLedger()`, both implementing `IngestLedger`.
- **Algorithm for `execute`:**
  1. If `retry_failed`, call `ledger.reset_failed()`.
  2. `retry = ledger.retry_candidates(max_attempts)` → `fetch_ids({e.source_id for e in retry})` (skip the call when empty).
  3. `since` defaults to `ledger.latest_done_date()` or `clock().date() - 7 days`. Then `fetch_new(since, exclude_ids=done_ids() | retry ids)`.
  4. Merge both results. Each transcript passes `title_filter` before anything else; filtered ones are only counted. Process transcripts sorted by `(meeting_date, email_time)`.
  5. For each transcript: `slug = resolve(title)`.
     - Dry run → line `would_process`, nothing recorded.
     - Otherwise run `make_run(slug).execute(...)`.
     - `RunResult.error` is None → record `done` (`count_attempt=True`), line `processed`.
     - Otherwise → record `failed` (`count_attempt=True`), line `failed` with the error.
     - Any exception → record `failed` with `str(e)`, and continue.
  6. For each problem (unless dry run):
     - `kind == "no_transcript"` and `clock() - email_time < pending_window` → record `pending` (`count_attempt=False`), line `pending`.
     - Otherwise → record `failed` (`count_attempt=True`), line `failed`.
  7. Ids from the retry list with `attempts >= max_attempts` → line `skipped` (never fetched).

- [ ] **Step 1: Failing tests:**
  - **Contract** (`IngestLedgerContract`, run for both ledgers):
    - `test_record_and_get`
    - `test_attempts_increment_only_when_counted`
    - `test_retry_candidates_include_pending_and_failed_under_cap`
    - `test_reset_failed_zeroes_attempts_returns_count`
    - `test_done_ids_and_latest_done_date`
    - `test_upsert_keeps_single_row`
  - **Use case**, with `FakeSource` (scripted `FetchResult`s, records calls), a fake `make_run` returning a stub with a fixed `RunResult`, and a fixed clock:
    - `test_processes_oldest_first`
    - `test_failed_earlier_email_retried_after_later_success` (Review Focus 2)
    - `test_missing_transcript_pending_then_processed` (Review Focus 1)
    - `test_missing_transcript_after_window_counts_as_failed`
    - `test_three_failures_then_skipped`
    - `test_retry_failed_resets`
    - `test_filtered_not_recorded_only_counted`
    - `test_dry_run_records_nothing`
    - `test_each_meeting_routed_to_own_tracker` (Review Focus 5: two titles on one day → `make_run` called with two different slugs)
    - `test_exception_in_one_item_does_not_stop_others`
    - `test_default_since_seven_days_on_empty_ledger`
- [ ] **Step 2:** Run the new test files. Expected: FAIL.
- [ ] **Step 3:** Implement. The SQLite ledger has one table `ingest(source_id PK, meeting_slug, meeting_date, email_time, status, attempts, detail, updated_at)`.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat: IngestTranscripts use case with retry/pending ledger`

### Task 3: Google credentials + Docs transcript reader

**Files:** Create `data/google/__init__.py`, `data/google/credentials.py`, `data/google/docs_transcript_reader.py`, `tests/data/fakes_google.py`, `tests/data/test_google_credentials.py`, `tests/data/test_docs_transcript_reader.py`. Modify `requirements.txt` (the three pins) and `.gitignore`.

**Interfaces (produces):**
- `SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/documents.readonly"]`
- `class GoogleAuthError(Exception)`, whose message includes the setup hint "see README › Email ingest setup".
- `load_google_credentials(credentials_file: Path, token_file: Path, interactive: bool = True) -> google.oauth2.credentials.Credentials`:
  - load the token;
  - refresh it if expired;
  - otherwise run `InstalledAppFlow.from_client_secrets_file(...).run_local_server(port=0)` when `interactive`;
  - write the token with `chmod 600` and create its parent dir.
  - **Errors:** a missing credentials file → `GoogleAuthError`. A `RefreshError` or an `access_denied`/`admin_policy_enforced` error → `GoogleAuthError` with the reason.
- `GoogleDocsTranscriptReader(docs_service)`: `read(doc_id: str) -> str | None` returns flattened text of the Transcript tab, or None when the tab is missing or empty.
  - `HttpError` 403/404 → raises `DocAccessError(doc_id, status)`, defined in this module.
  - **Flattening:** for each structural element in the tab body, take the paragraph text runs (`textRun.content`). Tables are flattened cell by cell, row-major, with a tab between cells. Collapse 3+ newlines to 2, then strip.
- `tests/data/fakes_google.py`: `FakeDocsService` (`documents().get(...).execute()` returns a supplied dict, or raises a supplied `HttpError`) and `FakeGmailService` (`users().messages().list/get(...).execute()` with paging). All fixture content is synthetic.

- [ ] **Step 1: Failing tests:**
  - `test_missing_credentials_file_raises_auth_error`
  - `test_refresh_error_becomes_auth_error` (monkeypatch `Credentials.from_authorized_user_file` to return an expired stub whose refresh raises `RefreshError`)
  - `test_token_written_with_0600` (monkeypatch the flow to return a stub with `.to_json()`)
  - `test_reads_transcript_tab_case_insensitive`
  - `test_finds_nested_child_tab` (Review Focus 4)
  - `test_flattens_tables_and_empty_paragraphs` (Review Focus 4)
  - `test_no_transcript_tab_returns_none`
  - `test_empty_transcript_returns_none`
  - `test_403_raises_doc_access_error`
- [ ] **Step 2:** Run `.venv/bin/pip install -r requirements.txt`, then the tests. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(data): Google credentials and Docs Transcript-tab reader`

### Task 4: Gmail Gemini notes source

**Files:** Create `data/google/gmail_gemini_source.py` and `tests/data/test_gmail_gemini_source.py`.

**Interfaces:**
- Consumes: `GoogleDocsTranscriptReader`, `DocAccessError` (Task 3); `TranscriptSource`, `FetchResult`, `MeetingTranscript`, `FetchProblem` (Task 1).
- Produces: `GmailGeminiNotesSource(gmail_service, reader: GoogleDocsTranscriptReader, user_id: str = "me")`, implementing `TranscriptSource`.
- **Behaviour:**
  - **`fetch_new`:** lists with the Global Constraints query, following `nextPageToken`. For each id not in `exclude_ids`, gets the message with `format="full"`.
  - **`fetch_ids`:** gets each id directly.
  - **Subject:** from the `Subject` header, parsed with `^Notes:\s*[“"](?P<title>.+?)[”"]\s+(?P<date>[A-Z][a-z]{2} \d{1,2}, \d{4})$` → `meeting_date` via `datetime.strptime(date, "%b %d, %Y")`.
  - **`email_time`:** from `internalDate` (ms), UTC.
  - **Doc id:** taken from the decoded `text/html` part (base64url), or from `text/plain` if there's no HTML, with regex `https://docs\.google\.com/document/d/([A-Za-z0-9_-]+)`.
  - **Problems:**
    - unparseable subject or no doc link → `FetchProblem(kind="unparseable")`;
    - reader returns None → `kind="no_transcript"`;
    - `DocAccessError` → `kind="no_access"`.
  - Never raises for a single message.

- [ ] **Step 1: Failing tests** (synthetic fixtures built by a helper `make_message(id, subject, html, internal_ms)`):
  - `test_parses_subject_curly_and_straight_quotes`
  - `test_extracts_doc_id_from_html`
  - `test_falls_back_to_plain_text_part`
  - `test_paging_follows_next_page_token`
  - `test_exclude_ids_not_fetched`
  - `test_fetch_ids_fetches_specific_messages`
  - `test_no_transcript_becomes_problem`
  - `test_doc_access_error_becomes_problem`
  - `test_bad_subject_becomes_unparseable_problem`
  - `test_results_sorted_oldest_first`
  - `test_query_contains_sender_subject_and_after_date` (asserts the exact query string for `since=date(2026,11,24)` → `after:2026/11/24`)
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(data): Gmail Gemini notes transcript source`

### Task 5: Wiring + CLI (`ingest`, `tracker list --meeting`)

**Files:** Create `presentation/meeting_aliases.py`, `tests/presentation/test_meeting_aliases.py`, `tests/presentation/test_cli_ingest.py`. Modify `presentation/di.py`, `presentation/cli.py`, `tests/test_architecture.py`.

**Interfaces:**
- `load_or_create_aliases(path: Path) -> dict[str, str]`: creates the file with the default alias from Global Constraints when missing. Invalid JSON → `ValueError` naming the file.
- `di.build_ingest(engine_name: str, model: str | None, *, credentials_file: Path | None = None, token_file: Path | None = None, aliases_file: Path | None = None, meetings_dir: Path = Path("data_store/meetings"), ledger_path: Path = Path("data_store/ingest.db"), trace_dir: Path = Path("traces"), interactive_auth: bool = True) -> IngestTranscripts`:
  - the env defaults come from Global Constraints;
  - builds Gmail and Docs services via `googleapiclient.discovery.build("gmail","v1",credentials=…, cache_discovery=False)` and `build("docs","v1",…)`;
  - `make_run(slug)` returns a fresh `ProcessTranscript` on `meetings_dir/<slug>.db` (reusing `build_process_transcript`);
  - the title filter comes from `INGEST_TITLE_FILTER`;
  - the clock is `datetime.now(UTC)`.
- CLI `ingest [--since YYYY-MM-DD] [--dry-run] [--retry-failed] [--engine …] [--model …]`:
  - prints one row per line (`date | meeting | outcome | writes or error`) plus `processed P · failed F · pending N · skipped S · filtered X`;
  - exit 0 when no `failed`; 1 when any `failed`; **2** on `GoogleAuthError`, printing its message without a traceback (Review Focus 3).
- CLI `tracker list --meeting <slug>`: same as `--db data_store/meetings/<slug>.db`. Unknown slug → `error: no tracker for meeting '<slug>' (known: …)`, exit 1.
- Architecture guard: forbid `google`, `googleapiclient` and `google_auth_oauthlib` imports in `domain/**` and `presentation/**`. Presentation reaches them only through di's data imports; that's allowed because di imports `standup_copilot.data.google…`, not google directly.

- [ ] **Step 1: Failing tests:**
  - `test_aliases_file_created_with_default` (tmp_path)
  - `test_aliases_invalid_json_names_file`
  - `test_cli_ingest_prints_report_exit_0`: monkeypatch `di.build_ingest` to return an `IngestTranscripts` built from fakes; no network.
  - `test_cli_ingest_exit_1_on_failed`
  - `test_cli_ingest_auth_error_exit_2_no_traceback`
  - `test_cli_ingest_dry_run_flag_passed`
  - `test_tracker_list_meeting`
  - `test_tracker_list_unknown_meeting_lists_known`
  - `test_architecture_forbids_google_in_domain_and_presentation`
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `.venv/bin/pytest -q`. Expected: PASS.
- [ ] **Step 5: Commit** `feat(presentation): ingest CLI and DI wiring with per-meeting trackers`

### Task 6: UI tab, docs, live check (stops for user OAuth setup)

**Files:** Modify `presentation/web.py`, `presentation/web_helpers.py`, `README.md`, `DECISIONS.md`. Create `tests/presentation/test_web_ingest_tab.py` and `docs/ingest-launchd.md`.

**Interfaces:**
- `web_helpers.ingest_rows(report: IngestReport) -> list[dict]`, with keys `date, meeting, outcome, writes, error`.
- `web_helpers.list_meetings(meetings_dir: Path) -> list[str]`: slugs from `*.db`, sorted.
- Tab **`5 · My standups`**:
  - an auth status line;
  - a **"Fetch latest standups"** button that runs `di.build_ingest(engine, model).execute(None)` inside `st.spinner`;
  - the report table;
  - a meeting picker → `tracker_rows` of that meeting's db.
  - On `GoogleAuthError`, show `st.warning` with the README setup steps. Never raise.
  - The four demo tabs are unchanged.
- **Env overrides for tests:** `STANDUP_MEETINGS_DIR` and `STANDUP_INGEST_LEDGER`, defaults resolved against the project root, same as the existing settings.

- [ ] **Step 1: Failing tests** (AppTest + fakes, no network):
  - `test_tab5_renders`
  - `test_fetch_button_shows_report`
  - `test_auth_error_shows_setup_warning`
  - `test_meeting_picker_lists_trackers`
  - `test_ingest_rows_format`
- [ ] **Step 2–4:** Implement until `.venv/bin/pytest -q` passes.
- [ ] **Step 5: Docs:**
  - README section **"Email ingest setup"** with the 7 setup steps from spec §5.5, plus the `ingest` commands and privacy notes;
  - `docs/ingest-launchd.md` with a sample plist (weekdays 10:00–19:00, every 30 min, log to `data_store/ingest.log`), not installed;
  - a DECISIONS entry dated 2026-12-0X: "Email ingest (Gmail + Docs, read-only)", summarising the design decisions.
- [ ] **Step 6: Commit** `feat(presentation): My standups tab; docs: email ingest setup`
- [ ] **Step 7: STOP. User setup:**
  1. Ask the user to complete the README setup (Google Cloud project, the two APIs, OAuth Desktop client, `credentials.json`).
  2. Then run `.venv/bin/python -m standup_copilot ingest --dry-run` in their own terminal via `! …`, so the browser consent happens on their machine.
  3. If consent fails with an admin-policy error, stop and report. The Apps Script fallback needs a new design.
- [ ] **Step 8: Live check, after the user confirms setup works (foreground):**
  1. Run `ingest --dry-run`: expect `would_process` lines for the recent Acme and Globex notes, and a non-zero filtered count if other Gemini notes exist.
  2. Run `ingest --since <3 days ago>`: expect `processed` lines, with trackers in `data_store/meetings/acme-standup.db` and `globex-daily-standup.db`.
  3. Run `tracker list --meeting acme-standup`.
  4. Record **counts only** in DECISIONS: no meeting content, names or transcript text.
  5. Confirm `git status` shows no `data_store/`, token or credentials files.
- [ ] **Step 9: Commit** `docs: email ingest live check (counts only)`
