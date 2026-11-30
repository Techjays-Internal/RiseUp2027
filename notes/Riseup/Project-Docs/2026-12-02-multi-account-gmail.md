---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "docs/superpowers/plans/2026-12-02-multi-account-gmail.md"
updated: 2026-12-04
---

> [!info] Mirrored from `docs/superpowers/plans/2026-12-02-multi-account-gmail.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Multi-account Gmail Connect Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Connect any number of the owner's Google accounts from the Streamlit page, ingest Gemini standup notes from all of them in every run, dedupe across mailboxes, and remove the demo UI.

**Architecture:** A new domain `Account` entity and `AccountStore` interface; a file-backed store, a Google connector and a `MultiAccountTranscriptSource` (composing today's `GmailGeminiNotesSource`, one per account) in `data/google/`. Source ids become `<account-key>:<gmail-id>`. `IngestTranscripts` gains a cross-account problem-dedup rule; the ledger gains four small queries. `web.py` is rewritten as a single standups page.

**Tech Stack:** Python 3.13, Streamlit (AppTest for UI tests), google-auth / google-auth-oauthlib / google-api-python-client, sqlite3, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-multi-account-gmail-design.md`

## Global Constraints

- Clean Architecture (`CLAUDE.md`): `domain/` imports no `data/`, `presentation/`, Google or I/O libs; only `presentation/di.py` builds `data` classes; `tests/test_architecture.py` stays green.
- Every new interface gets a contract test suite; every implementation (incl. in-memory fakes) subclasses it.
- Scopes unchanged: `gmail.readonly` + `documents.readonly` (`SCOPES` in `data/google/credentials.py`).
- Account key = first 12 hex chars of `sha256(email.strip().lower())`. Source id = `f"{key}:{gmail_id}"`. Email addresses never go into the ledger, traces, notes or git.
- Tokens: `~/.config/standup_copilot/accounts/<key>.json`, dir `0700`, files `0600`, atomic writes (reuse `_write_token`). Index: `accounts/accounts.json` (same perms).
- New-account backfill: 7 days (`DEFAULT_BACKFILL`).
- Sign-in timeout: 180 s.
- Fixed copy: zero accounts → `"No Gmail account connected; connect one in the web page"`; expired-account retry reason → `"account sign-in expired"`; disconnect settle detail → `"account disconnected"`; problem dedup detail → `"already processed via another account"`.
- Run the suite with `.venv/bin/python -m pytest -q`.

## Review Focus

1. **Offline run** (google-auth `TransportError` on refresh is mapped to `GoogleAuthError`): every account is marked `needs_sign_in`, but the next online run must mark them `ok` again. Accounts are retried every run, never skipped by status → test in Task 4.
2. **The owner types one address but picks another in Google's chooser:** the account saved is the one Gmail reports, and reconnecting an existing account replaces its token without duplicating it → test in Task 6.
3. **Disconnect while the scheduled ingest is running:** disconnect takes the ingest lock and reports "busy" instead of racing the ledger → test in Task 8.
4. **Upgrade with an expired legacy token:** nothing is migrated, nothing is lost; the bare ledger ids are prefixed to the first account connected afterwards → test in Task 6.
5. **Email links for a second account** open that account's mailbox (`authuser=`), not `u/0` → test in Task 8.

---

### Task 1: Account entity, key rule, AccountStore interface

**Files:**
- Create: `standup_copilot/domain/entities/account.py`, `standup_copilot/domain/rules/accounts.py`, `standup_copilot/domain/repositories/account_store.py`
- Create: `standup_copilot/data/repositories/in_memory_account_store.py`
- Test: `tests/domain/test_accounts.py`, `tests/contracts/account_store_contract.py`, `tests/data/test_in_memory_account_store.py`

**Interfaces:**
- Produces:
  - `Account` (frozen pydantic): `key: str`, `email: str`, `status: Literal["ok", "needs_sign_in"] = "ok"`, `last_error: str = ""`, `last_fetched: datetime | None = None` (tz-aware, stored UTC)
  - `account_key(email: str) -> str`; `split_source_id(source_id: str) -> tuple[str, str]` (`("", source_id)` when there is no `:`); `join_source_id(key: str, message_id: str) -> str`
  - `AccountStore(ABC)`: `list() -> list[Account]` (sorted by email), `get(key) -> Account | None`, `mark_ok(key: str, fetched_at: datetime) -> None`, `mark_needs_sign_in(key: str, error: str) -> None`, `remove(key: str) -> None` (unknown key: no-op)
  - `InMemoryAccountStore(AccountStore)` with an extra test helper `add(account: Account)`

- [ ] **Step 1: Write failing tests**
  - `test_account_key_is_stable_and_case_insensitive`: `account_key(" You@Gmail.com ") == account_key("you@gmail.com")`, `len == 12`, all hex, differs for `other@gmail.com`.
  - `test_split_and_join_source_id`: `split_source_id("abc123def456:18c9") == ("abc123def456", "18c9")`; `split_source_id("18c9") == ("", "18c9")`; join round-trips.
  - Contract (`AccountStoreContract`, fixture `store` pre-seeded via a `seed(store, account)` fixture hook): list sorted by email; `mark_needs_sign_in` sets status + error and keeps `last_fetched`; `mark_ok` sets `ok`, clears error, sets `last_fetched`; `remove` drops it; `remove("nope")` no-op; `mark_*` on unknown key no-op.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/domain/test_accounts.py tests/data/test_in_memory_account_store.py -q` → FAIL (import errors).
- [ ] **Step 3: Implement** the entity, rules (`hashlib`, stdlib), ABC, in-memory store.
- [ ] **Step 4: Run** same command + `tests/test_architecture.py` → PASS.
- [ ] **Step 5: Commit** `feat(domain): Account entity, account key rule, AccountStore`

---

### Task 2: Ledger queries for accounts

**Files:**
- Modify: `standup_copilot/domain/repositories/ingest_ledger.py`, `standup_copilot/data/repositories/sqlite_ingest_ledger.py`, `standup_copilot/data/repositories/in_memory_ingest_ledger.py`
- Test: `tests/contracts/ingest_ledger_contract.py`

**Interfaces:**
- Produces (new abstract methods on `IngestLedger`):
  - `settle_prefix(prefix: str, detail: str) -> int`: every `pending`/`failed` entry whose `source_id` starts with `prefix` becomes `done` with `detail`, attempts unchanged; returns count.
  - `prefix_bare_ids(prefix: str) -> int`: every `source_id` without `:` is renamed to `prefix + source_id`; returns count.
  - `has_prefix(prefix: str) -> bool`.
  - `done_meetings() -> dict[tuple[str, date], set[str]]`: `(meeting_slug, meeting_date) -> source_ids` of `done` entries with non-empty slug and non-null date.

- [ ] **Step 1: Write failing contract tests**
  - `test_settle_prefix_only_touches_open_rows_with_prefix`: rows `k1:a` pending, `k1:b` failed, `k1:c` done (detail "x"), `k2:d` failed → `settle_prefix("k1:", "account disconnected") == 2`; `k1:a`/`k1:b` are done with that detail; `k1:c` detail still "x"; `k2:d` still failed.
  - `test_prefix_bare_ids_renames_only_bare`: `m1`, `k1:m2` → returns 1; `get("k9:m1")` keeps all fields; `get("m1") is None`; `k1:m2` untouched; second call returns 0.
  - `test_has_prefix`.
  - `test_done_meetings_groups_by_slug_and_date`: two done rows same slug/date → one key with both ids; failed row and slug-less row excluded.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/data/test_sqlite_ingest_ledger.py tests/data/test_in_memory_ingest_ledger.py -q` → FAIL.
- [ ] **Step 3: Implement** in both ledgers (SQLite: `UPDATE ... WHERE source_id LIKE ? ESCAPE` with the prefix escaped, `instr(source_id, ':') = 0`).
- [ ] **Step 4: Run** same → PASS.
- [ ] **Step 5: Commit** `feat(ledger): prefix settle/rename and done-meeting queries`

---

### Task 3: File-backed account store (tokens on disk)

**Files:**
- Create: `standup_copilot/data/google/file_account_store.py`
- Test: `tests/data/test_file_account_store.py`

**Interfaces:**
- Consumes: Task 1 `Account`, `AccountStore`, `account_key`; `_write_token` from `data/google/credentials.py` (rename it public `write_private_file(path, text)`, keep behaviour, update its caller).
- Produces: `FileAccountStore(directory: Path, revoke: Callable[[str], None] = lambda token_json: None)`, implementing `AccountStore`, plus:
  - `put(email: str, token_json: str) -> Account` — writes `<key>.json`, upserts the index entry with status `ok` (keeps `last_fetched` if the account existed).
  - `token_path(key: str) -> Path`
  - `remove(key)` calls `revoke(token_json)` first (any exception swallowed), then deletes the token and the index entry.

- [ ] **Step 1: Write failing tests**: `TestFileAccountStore(AccountStoreContract)` (seed via `put`); `test_put_writes_0600_files_in_0700_dir`; `test_put_same_email_twice_replaces_token_no_duplicate`; `test_remove_revokes_then_deletes`; `test_remove_when_revoke_raises_still_deletes`; `test_index_survives_new_instance`; `test_corrupt_index_reads_as_empty_not_crash`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/data/test_file_account_store.py -q` → FAIL.
- [ ] **Step 3: Implement.** Index JSON shape: `{"<key>": {"email", "status", "last_error", "last_fetched"}}`.
- [ ] **Step 4: Run** same + `tests/data/test_google_credentials.py` → PASS.
- [ ] **Step 5: Commit** `feat(data): file-backed Google account store`

---

### Task 4: MultiAccountTranscriptSource

**Files:**
- Create: `standup_copilot/data/google/multi_account_source.py`
- Test: `tests/data/test_multi_account_source.py`

**Interfaces:**
- Consumes: `AccountStore`, `split_source_id`/`join_source_id`, `TranscriptSource`, `FetchResult`, `FetchProblem`, `GoogleAuthError`.
- Produces: `MultiAccountTranscriptSource(store: AccountStore, make_source: Callable[[Account], TranscriptSource], has_history: Callable[[str], bool], today: Callable[[], date], clock: Callable[[], datetime])`, a `TranscriptSource`.

Behaviour (each bullet is a test, fake per-account sources returning bare Gmail ids):
- [ ] **Step 1: Write failing tests**
  - `test_ids_are_prefixed_per_account` — transcripts, problems and `filtered_ids` all come back `key:id`; results merged and transcripts sorted by `(meeting_date, email_time)`.
  - `test_fetch_ids_routes_by_prefix` — each account's source sees only its own bare ids; ids with an unknown key or no prefix are left out.
  - `test_new_account_backfills_seven_days` — `has_history(key + ":")` False → that account's `fetch_new` gets `min(since, today() - 7 days)`; account with history gets `since`.
  - `test_auth_error_on_one_account_is_isolated` — account A's `make_source` (or its fetch) raises `GoogleAuthError`; B's items returned; `store.get(A).status == "needs_sign_in"`; `store.get(B).status == "ok"` and `last_fetched == clock()`.
  - `test_expired_account_retry_ids_come_back_unavailable` — `fetch_ids({"A:1"})` with A failing auth → one `FetchProblem(kind="unavailable", reason="account sign-in expired", source_id="A:1")`.
  - `test_needs_sign_in_account_is_retried_and_recovers` (Review Focus 1) — A starts `needs_sign_in`; its source works → A is `ok` after `fetch_new`.
  - `test_all_accounts_fail_auth_raises` — raises `GoogleAuthError`.
  - `test_no_accounts_raises_with_connect_message` — `GoogleAuthError` whose message contains `"No Gmail account connected; connect one in the web page"`.
  - `test_non_auth_error_on_one_account_is_isolated` — A raises `OSError` in `fetch_new` → B's items returned, A `last_error` set, status unchanged; all accounts raising re-raises the first.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/data/test_multi_account_source.py -q` → FAIL.
- [ ] **Step 3: Implement.** Re-id frozen models with `model_copy(update={"source_id": ...})`. A per-account source is built once per call (`make_source(account)` inside the try).
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(data): multi-account transcript source`

---

### Task 5: Cross-account problem dedup in IngestTranscripts

**Files:**
- Modify: `standup_copilot/domain/usecases/ingest_transcripts.py`
- Test: `tests/domain/test_ingest_transcripts.py`

**Interfaces:**
- Consumes: `IngestLedger.done_meetings()` (Task 2), `split_source_id` (Task 1).
- Produces: constant `OTHER_ACCOUNT = "already processed via another account"`.

Rule: a `FetchProblem` of kind `no_access`, `no_transcript` or `unparseable` with a title and a date, whose resolved `(slug, meeting_date)` is either in `done_meetings()` with a source id of a **different** account key, or matches a transcript from a different account key in this same run, is recorded `done` with `OTHER_ACCOUNT`, no attempt, outcome `skipped`. `unavailable` problems are never deduped. Build the in-run map from `transcripts` before the problem loop (problems are still handled first, so ordering/blockers are unchanged).

- [ ] **Step 1: Write failing tests**
  - `test_no_access_copy_of_meeting_done_via_other_account_is_skipped` (ledger has `A:1` done for `larkspur-standup` 2026-01-05; source yields `B:2` no_access same title/date → line outcome `skipped`, error `OTHER_ACCOUNT`, ledger `B:2` done, attempts 0).
  - `test_same_run_transcript_from_other_account_dedupes_problem` (`A:1` transcript + `B:2` no_access same meeting in one run → `A:1` processed, `B:2` skipped).
  - `test_same_account_problem_is_not_deduped` (`A:1` done, `A:3` no_access same meeting → failed as today).
  - `test_unavailable_problem_is_not_deduped`.
  - `test_same_doc_from_two_accounts_processed_once` (two transcripts, same `doc_url`, keys A and B → one processed, one skipped `SAME_DOC`).
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/domain/test_ingest_transcripts.py -q` → new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the whole file → PASS (no existing test changes).
- [ ] **Step 5: Commit** `feat(ingest): skip a mailbox's unreadable copy of a meeting done via another account`

---

### Task 6: Connect, disconnect and legacy migration

**Files:**
- Create: `standup_copilot/data/google/account_connector.py`, `standup_copilot/data/google/legacy_migration.py`, `standup_copilot/domain/usecases/disconnect_account.py`
- Modify: `standup_copilot/data/google/services.py` (add `read_profile_email(gmail_service) -> str` via `users().getProfile(userId="me")`), `standup_copilot/data/google/credentials.py` (add `revoke_token(token_json: str) -> None`: POST `https://oauth2.googleapis.com/revoke` with the refresh token, 10 s timeout)
- Test: `tests/data/test_account_connector.py`, `tests/data/test_legacy_migration.py`, `tests/domain/test_disconnect_account.py`

**Interfaces:**
- Consumes: `FileAccountStore.put/list` (Task 3), `IngestLedger.prefix_bare_ids/settle_prefix` (Task 2), `load_google_credentials`.
- Produces:
  - `ConnectError(Exception)`.
  - `GoogleAccountConnector(credentials_file: Path, store: FileAccountStore, migration: LegacyMigration, run_flow: Callable[[Path, str], Credentials], profile_email: Callable[[Credentials], str])` with `connect(login_hint: str) -> Account`. Default `run_flow` = `InstalledAppFlow.from_client_secrets_file(...).run_local_server(port=0, login_hint=hint, timeout_seconds=180)`. Any flow/profile exception → `ConnectError` (Google "access_denied" text kept); missing `credentials_file` → `ConnectError` naming the README section. After `put`, calls `migration.after_connect(account.key)`.
  - `LegacyMigration(legacy_token: Path, credentials_file: Path, store: FileAccountStore, ledger: IngestLedger, profile_email)` with `run() -> None` (legacy token exists and store empty: load it non-interactive; on success `put` it, `prefix_bare_ids(key + ":")`, rename token to `google_token.json.migrated`; on `GoogleAuthError` do nothing) and `after_connect(key: str) -> None` (if `ledger.prefix_bare_ids(key + ":") > 0`, rename the legacy token the same way if present).
  - `DisconnectAccount(store: AccountStore, ledger: IngestLedger).execute(key: str) -> int` — `settle_prefix(key + ":", "account disconnected")`, then `store.remove(key)`; returns settled count.

- [ ] **Step 1: Write failing tests**
  - Connector: `test_connect_saves_account_gmail_reports_not_typed_hint` (hint `a@x.com`, profile says `b@x.com` → stored email `b@x.com`) (Review Focus 2); `test_reconnect_replaces_token`; `test_flow_error_raises_connect_error_and_stores_nothing`; `test_missing_credentials_file_raises_connect_error`; `test_connect_passes_login_hint_to_flow`.
  - Migration: `test_valid_legacy_token_migrates_account_and_ledger`; `test_expired_legacy_token_migrates_nothing` (Review Focus 4); `test_after_connect_prefixes_bare_ids_to_first_connected_account`; `test_run_is_noop_when_accounts_exist`.
  - Disconnect: `test_disconnect_settles_open_rows_then_removes_account` (InMemory store + ledger).
- [ ] **Step 2: Run** the three test files → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat: connect/disconnect Google accounts and migrate the legacy token`

---

### Task 7: Wiring (di) and CLI

**Files:**
- Modify: `standup_copilot/presentation/di.py`, `standup_copilot/presentation/cli.py`, `.env.example`
- Test: `tests/presentation/test_cli_ingest.py`, new `tests/presentation/test_di_accounts.py`

**Interfaces:**
- Consumes: Tasks 3–6.
- Produces in `di`:
  - `ACCOUNTS_DIR = CONFIG_DIR / "accounts"` (env override `STANDUP_ACCOUNTS_DIR`)
  - `list_accounts() -> list[Account]` (runs `LegacyMigration.run()` first; no network unless a legacy token exists)
  - `connect_account(login_hint: str) -> Account`; re-exports `ConnectError`
  - `disconnect_account(key: str) -> int`
  - `build_ingest(engine_name, model, *, accounts_dir=None, credentials_file=None, aliases_file=None, meetings_dir=None, ledger_path=None, trace_dir=None)` — `interactive_auth` and `token_file` removed; source = `MultiAccountTranscriptSource` whose `make_source` loads `load_google_credentials(credentials_file, store.token_path(a.key), interactive=False)` and builds today's `GmailGeminiNotesSource` with the title filter.
  - `google_connected()` removed (callers use `list_accounts()`).
- CLI `ingest`: `--non-interactive` stays accepted (no-op, help text says ingest never opens a browser). After the report, print one line per account with `needs_sign_in`: `"account {email} needs sign-in: connect it again in the web page"`. Exit 2 (existing `EXIT_AUTH`) only when `GoogleAuthError` propagates.

- [ ] **Step 1: Write failing tests** — `test_build_ingest_uses_every_account` (two fake token files + monkeypatched `load_google_credentials`/services → source sees both); `test_cli_ingest_prints_needs_sign_in_accounts`; `test_cli_ingest_no_accounts_exits_2_with_connect_message`; update existing `test_cli_ingest.py` tests that pass `interactive_auth`.
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/presentation/test_cli_ingest.py tests/presentation/test_di_accounts.py -q` → FAIL.
- [ ] **Step 3: Implement**; update `.env.example` (drop `GOOGLE_TOKEN_FILE`, add `STANDUP_ACCOUNTS_DIR`).
- [ ] **Step 4: Run** full suite → PASS.
- [ ] **Step 5: Commit** `feat(presentation): wire multi-account ingest into di and CLI`

---

### Task 8: Standups page; remove the demo

**Files:**
- Rewrite: `standup_copilot/presentation/web.py`
- Modify: `standup_copilot/presentation/web_helpers.py`
- Delete: `demo/` (folder), `tests/presentation/test_web_app.py`; demo/eval/trace tests in `tests/presentation/test_web_helpers.py`
- Test: `tests/presentation/test_web_ingest_tab.py` → rename to `tests/presentation/test_web_page.py`

**Interfaces:**
- Consumes: `di.list_accounts/connect_account/disconnect_account/build_ingest`, `ingest_lock`.
- Produces in `web_helpers`: `account_rows(accounts: list[Account]) -> list[dict]`; `gmail_link(line, emails: dict[str, str]) -> str` → `https://mail.google.com/mail/?authuser={email}#all/{gmail_id}` (always, for every row with a source id); `ingest_rows(report, emails)` gains an `account` column (email, or `""`); `meeting_label` uses the Gmail-id part of the source id for the short tag. Remove `DEMO_DB`, `DEMO_DAYS`, `DemoSettings`/`settings_from_env`, `reset_demo_db`, `latest_results`, `case_rows`, `results_summary`, `trace_rows`, `trace_table`, `display_kind`, `to_display`, `relative_trace_locations`, `run_rows`, `HIGHLIGHT_STATUSES`, and anything else not imported by `web.py` or `cli.py` after the rewrite (grep to confirm).

Page (sidebar engine selector stays; title "Standup Copilot"): accounts list (email, status, last fetched, `[Reconnect]` when `needs_sign_in`, `[Disconnect]`), email `text_input` + "Sign in with Google" button (spinner text: `"Finish signing in in the browser tab that just opened…"`; `ConnectError` → `st.error`, accounts unchanged), "Fetch latest standups", report table, meeting trackers with an "Open items only" toggle. Disconnect runs under `ingest_lock`; busy → existing `INGEST_BUSY` info.

- [ ] **Step 1: Write failing AppTests** (monkeypatch `di` functions): `test_page_lists_accounts_with_status`; `test_sign_in_button_calls_connect_with_typed_email`; `test_connect_error_shows_error_not_exception`; `test_disconnect_calls_di_and_refreshes`; `test_disconnect_while_ingest_running_shows_busy` (Review Focus 3); `test_no_accounts_shows_connect_prompt`; `test_report_rows_link_to_right_mailbox` (Review Focus 5: second account's row link contains `authuser=b%40x.com` or `authuser=b@x.com`); keep existing fetch/busy/meeting-picker/corrupt-db tests, adapted; `test_no_demo_tabs` (no tab labels containing "Day-1", "Evals").
- [ ] **Step 2: Run** `.venv/bin/python -m pytest tests/presentation -q` → FAIL.
- [ ] **Step 3: Implement** the page and helper changes; delete demo files and tests.
- [ ] **Step 4: Run** full suite → PASS; `grep -rn "demo" standup_copilot` returns nothing user-facing.
- [ ] **Step 5: Commit** `feat(web): single standups page with Gmail account connect; remove demo`

---

### Task 9: Docs and notes

**Files:**
- Modify: `README.md` (replace the demo sections with "Connect your Gmail accounts": Desktop OAuth client → `credentials.json`; consent screen External + **In production** for personal Gmail; connect from the page; disconnect; the one-time automatic migration), `docs/ingest-launchd.md` (all accounts; `--non-interactive` no-op; exit 2 only when no account can be read; 7-day note now about Testing mode only), `DECISIONS.md` (opaque account key, expired-sign-in = unavailable, disconnect settles, problem dedup)
- Obsidian (`notes/Riseup/`): Work-Log entry; new note `Multi-Account-Gmail-Connect.md` (frontmatter tags `rise-up-2027`, `standup-copilot`, `gmail`), linked from `Rise-Up-2027-Index.md`; tick items in `Standup-Copilot-Project-Plan.md`.

- [ ] **Step 1:** Edit the docs.
- [ ] **Step 2: Run** full suite → PASS; manual smoke: `.venv/bin/streamlit run standup_copilot/presentation/web.py`, connect one account, fetch.
- [ ] **Step 3: Commit** `docs: multi-account Gmail connect`
