import json
import stat

import pytest
from google.auth.exceptions import RefreshError

from standup_copilot.data.google import credentials as creds_mod
from standup_copilot.data.google.credentials import (
    GoogleAuthError,
    READ_SCOPES,
    REMINDER_SCOPES,
    SCOPES,
    token_has_scopes,
    load_google_credentials,
)
from tests.data.fakes_google import FakeGmailService, gmail_message


class _ExpiredStub:
    valid = False
    expired = True
    refresh_token = "r"

    def refresh(self, request):
        raise RefreshError("invalid_grant")

    def to_json(self):
        return "{}"


class _FlowStub:
    def run_local_server(self, port=0):
        class C:
            def to_json(self):
                return '{"token": "synthetic"}'
        return C()


def test_missing_credentials_file_raises_auth_error(tmp_path):
    with pytest.raises(GoogleAuthError, match="Email ingest setup"):
        load_google_credentials(tmp_path / "nope.json", tmp_path / "tok" / "token.json")


def test_refresh_error_becomes_auth_error(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"scopes": SCOPES}))
    monkeypatch.setattr(
        creds_mod.Credentials, "from_authorized_user_file",
        staticmethod(lambda path, scopes: _ExpiredStub()),
    )
    with pytest.raises(GoogleAuthError, match="invalid_grant"):
        load_google_credentials(cred, token, interactive=False)


def test_token_written_with_0600(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "secrets" / "token.json"
    monkeypatch.setattr(
        creds_mod.InstalledAppFlow, "from_client_secrets_file",
        staticmethod(lambda path, scopes: _FlowStub()),
    )
    load_google_credentials(cred, token)
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert stat.S_IMODE(token.parent.stat().st_mode) == 0o700
    assert "synthetic" in token.read_text()


def test_non_interactive_without_token_raises(tmp_path):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    with pytest.raises(GoogleAuthError):
        load_google_credentials(cred, tmp_path / "token.json", interactive=False)


def test_scopes_read_plus_reminders_only():
    assert READ_SCOPES == [
        "https://www.googleapis.com/auth/gmail.readonly",
        "https://www.googleapis.com/auth/documents.readonly",
    ]
    assert REMINDER_SCOPES == [
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/calendar.readonly",
    ]
    assert SCOPES == READ_SCOPES + REMINDER_SCOPES


def test_old_read_only_token_still_fetches(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    _token(token, READ_SCOPES)
    seen = []
    monkeypatch.setattr(creds_mod.Credentials, "from_authorized_user_file",
                        staticmethod(lambda path, scopes: seen.append(scopes) or _ValidStub()))
    load_google_credentials(tmp_path / "c.json", token, interactive=False)
    assert seen == [READ_SCOPES]  # loaded with what it actually holds


def test_old_token_for_reminders_says_reconnect(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    _token(token, READ_SCOPES)
    _patch_loader(monkeypatch, _ValidStub())
    with pytest.raises(GoogleAuthError, match="Reconnect"):
        load_google_credentials(tmp_path / "c.json", token, interactive=False,
                                required_scopes=SCOPES)


def test_token_has_scopes(tmp_path):
    token = tmp_path / "token.json"
    _token(token, READ_SCOPES)
    assert not token_has_scopes(token, REMINDER_SCOPES)
    _token(token, SCOPES)
    assert token_has_scopes(token, REMINDER_SCOPES)
    assert not token_has_scopes(tmp_path / "missing.json", REMINDER_SCOPES)


def test_fake_gmail_service_pages_and_gets():
    svc = FakeGmailService([gmail_message(f"m{i}") for i in range(3)], page_size=2)
    first = svc.users().messages().list(userId="me").execute()
    assert [m["id"] for m in first["messages"]] == ["m0", "m1"]
    second = svc.users().messages().list(userId="me", pageToken=first["nextPageToken"]).execute()
    assert [m["id"] for m in second["messages"]] == ["m2"]
    assert "nextPageToken" not in second
    assert svc.users().messages().get(userId="me", id="m2").execute()["id"] == "m2"


# ---- fix round 1 ----
class _ValidStub:
    valid = True
    expired = False
    refresh_token = "r"

    def to_json(self):
        return "{}"


class _RefreshOkStub:
    valid = False
    expired = True
    refresh_token = "r"

    def refresh(self, request):
        self.valid = True

    def to_json(self):
        return '{"token": "refreshed"}'


def _token(path, scopes=None):
    scopes = SCOPES if scopes is None else scopes
    path.write_text(json.dumps({"scopes": scopes, "refresh_token": "r"}))


def _patch_loader(monkeypatch, stub):
    calls = []

    def loader(path, scopes):
        calls.append(path)
        return stub

    monkeypatch.setattr(creds_mod.Credentials, "from_authorized_user_file", staticmethod(loader))
    return calls


def _patch_flow(monkeypatch):
    ran = []

    class F:
        def run_local_server(self, port=0):
            ran.append(1)

            class C:
                def to_json(self):
                    return '{"token": "fresh"}'
            return C()

    monkeypatch.setattr(creds_mod.InstalledAppFlow, "from_client_secrets_file",
                        staticmethod(lambda p, s: F()))
    return ran


def test_token_with_extra_scope_rejected_noninteractive(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    _token(token, SCOPES + ["https://mail.google.com/"])
    _patch_loader(monkeypatch, _ValidStub())
    with pytest.raises(GoogleAuthError, match="wrong scopes.*delete"):
        load_google_credentials(cred, token, interactive=False)


def test_token_with_extra_scope_runs_flow_interactive(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    _token(token, SCOPES + ["https://mail.google.com/"])
    _patch_loader(monkeypatch, _ValidStub())
    ran = _patch_flow(monkeypatch)
    load_google_credentials(cred, token)
    assert ran and "fresh" in token.read_text()


def test_existing_0644_token_replaced_with_0600(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    token.write_text("old")
    token.chmod(0o644)
    _patch_flow(monkeypatch)
    load_google_credentials(cred, token)
    assert stat.S_IMODE(token.stat().st_mode) == 0o600
    assert "fresh" in token.read_text()
    assert [p.name for p in tmp_path.iterdir() if "tmp" in p.name] == []


def test_valid_token_needs_no_credentials_file(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    _token(token)
    stub = _ValidStub()
    _patch_loader(monkeypatch, stub)
    assert load_google_credentials(tmp_path / "missing.json", token) is stub


def test_refreshable_token_needs_no_credentials_file(tmp_path, monkeypatch):
    token = tmp_path / "token.json"
    _token(token)
    stub = _RefreshOkStub()
    _patch_loader(monkeypatch, stub)
    assert load_google_credentials(tmp_path / "missing.json", token, interactive=False) is stub
    assert "refreshed" in token.read_text()


@pytest.mark.parametrize("content", ["not json", "[1, 2]", ""])
def test_corrupt_token_noninteractive_raises_auth_error(tmp_path, content):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    token.write_text(content)
    with pytest.raises(GoogleAuthError):
        load_google_credentials(cred, token, interactive=False)


def test_corrupt_token_interactive_runs_flow(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    token.write_text("not json")
    ran = _patch_flow(monkeypatch)
    load_google_credentials(cred, token)
    assert ran


def test_loader_valueerror_becomes_auth_error(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    _token(token)

    def boom(path, scopes):
        raise ValueError("missing fields")

    monkeypatch.setattr(creds_mod.Credentials, "from_authorized_user_file", staticmethod(boom))
    with pytest.raises(GoogleAuthError):
        load_google_credentials(cred, token, interactive=False)


def test_refresh_failure_interactive_falls_through_to_flow(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    _token(token)
    _patch_loader(monkeypatch, _ExpiredStub())
    ran = _patch_flow(monkeypatch)
    load_google_credentials(cred, token, interactive=True)
    assert ran and "fresh" in token.read_text()


def test_refresh_failure_noninteractive_says_delete_token(tmp_path, monkeypatch):
    cred = tmp_path / "credentials.json"
    cred.write_text("{}")
    token = tmp_path / "token.json"
    _token(token)
    _patch_loader(monkeypatch, _ExpiredStub())
    with pytest.raises(GoogleAuthError, match="delete.*token"):
        load_google_credentials(cred, token, interactive=False)


def test_fake_gmail_list_omits_messages_key_when_empty():
    assert "messages" not in FakeGmailService([]).users().messages().list(userId="me").execute()


def test_revoke_token_posts_refresh_token(monkeypatch):
    seen = {}

    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        seen["url"], seen["data"], seen["timeout"] = req.full_url, req.data, timeout
        return _Resp()

    monkeypatch.setattr(creds_mod.urllib.request, "urlopen", fake_urlopen)
    creds_mod.revoke_token(json.dumps({"token": "acc", "refresh_token": "ref"}))
    assert seen == {"url": "https://oauth2.googleapis.com/revoke", "data": b"token=ref", "timeout": 10}


def test_revoke_token_falls_back_to_access_token_and_skips_when_missing(monkeypatch):
    calls = []
    monkeypatch.setattr(creds_mod.urllib.request, "urlopen",
                        lambda req, timeout=None: calls.append(req.data) or __import__("contextlib").nullcontext())
    creds_mod.revoke_token(json.dumps({"token": "acc"}))
    creds_mod.revoke_token(json.dumps({}))
    assert calls == [b"token=acc"]


def test_read_profile_email_uses_gmail_profile():
    from standup_copilot.data.google.services import read_profile_email

    class _Svc:
        def users(self):
            return self

        def getProfile(self, userId):
            assert userId == "me"
            return type("R", (), {"execute": lambda s, num_retries=0: {"emailAddress": "me@x.com"}})()

    assert read_profile_email(_Svc()) == "me@x.com"
