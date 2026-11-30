"""di wiring for multi-account ingest: no network, tmp dirs, fake Google services."""
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.presentation import di


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setitem(di.ENGINES, "raw", lambda model: object())
    monkeypatch.setenv("STANDUP_ACCOUNTS_DIR", str(tmp_path / "acc"))
    monkeypatch.setenv("STANDUP_INGEST_LEDGER", str(tmp_path / "l.db"))
    monkeypatch.setenv("GOOGLE_CREDENTIALS_FILE", str(tmp_path / "c.json"))
    monkeypatch.setattr(di, "CONFIG_DIR", tmp_path / "cfg")
    return tmp_path


def _build(tmp_path):
    return di.build_ingest(
        "raw", None, accounts_dir=tmp_path / "acc", credentials_file=tmp_path / "c.json",
        aliases_file=tmp_path / "a.json", meetings_dir=tmp_path / "m",
        ledger_path=tmp_path / "l.db", trace_dir=tmp_path / "tr")


def test_build_ingest_uses_every_account(env, monkeypatch):
    store = FileAccountStore(env / "acc")
    keys = [store.put(e, json.dumps({"token": "t"})).key for e in ("a@x.test", "b@x.test")]
    loaded, built, preds = [], [], []
    monkeypatch.setattr(di, "load_google_credentials",
                        lambda c, t, interactive: loaded.append((Path(t), interactive)) or t)

    class Src:
        def __init__(self, tag):
            self.tag = tag

        def fetch_new(self, since, exclude_ids):
            from standup_copilot.domain.entities.meeting_transcript import FetchResult
            built.append(self.tag)
            return FetchResult()

    monkeypatch.setattr(di, "build_gmail_service", lambda creds: creds)
    monkeypatch.setattr(di, "build_docs_service", lambda creds: creds)
    monkeypatch.setattr(di, "GoogleDocsTranscriptReader", lambda docs: docs)
    monkeypatch.setattr(di, "GmailGeminiNotesSource",
                        lambda gmail, reader, title_predicate:
                        preds.append(title_predicate) or Src(gmail.name))

    uc = _build(env)
    uc.execute(None)

    assert sorted(p for p, _ in loaded) == sorted(env / "acc" / f"{k}.json" for k in keys)
    assert all(i is False for _, i in loaded)
    assert sorted(built) == sorted(f"{k}.json" for k in keys)
    assert len(preds) == 2 and all(p is uc._title_filter for p in preds)


def test_list_accounts_runs_migration_first(env, monkeypatch):
    calls = []

    class M:
        def run(self):
            calls.append("run")
            FileAccountStore(env / "acc").put("a@x.test", "{}")

    monkeypatch.setattr(di, "_migration", lambda *a, **k: M())
    accounts = di.list_accounts()
    assert calls == ["run"] and len(accounts) == 1


def test_list_accounts_without_migrate_skips_migration(env, monkeypatch):
    def boom(*a, **k):
        raise AssertionError("migration must not run")

    monkeypatch.setattr(di, "_migration", boom)
    FileAccountStore(env / "acc").put("a@x.test", "{}")
    assert len(di.list_accounts(migrate=False)) == 1


def test_disconnect_account_revokes_and_settles(env, monkeypatch):
    revoked = []
    monkeypatch.setattr(di, "revoke_token", revoked.append)
    acc = FileAccountStore(env / "acc").put("a@x.test", '{"token": "t"}')
    from standup_copilot.data.repositories.sqlite_ingest_ledger import SqliteIngestLedger
    ledger = SqliteIngestLedger(env / "l.db")
    ledger.record(f"{acc.key}:m1", "s", None, datetime(2026, 12, 1, tzinfo=UTC),
                  "pending", "", False)
    ledger.close()

    assert di.disconnect_account(acc.key) == 1
    assert revoked == ['{"token": "t"}']
    assert di.FileAccountStore(env / "acc").list() == []


def test_legacy_path_is_fixed_under_config_dir(env, monkeypatch):
    monkeypatch.setenv("GOOGLE_TOKEN_FILE", str(env / "other.json"))
    store = FileAccountStore(env / "acc")
    m = di._migration(store, None, env / "c.json")
    assert m._legacy == env / "cfg" / "google_token.json"
