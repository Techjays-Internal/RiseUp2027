"""Google OAuth credential loader (token cached on disk with 0600)."""
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from standup_copilot.domain.repositories.transcript_source import SourceAuthError

# Fetching notes needs only these; a token must always carry them.
READ_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
]
# Reminders: email yourself, read your calendar. Older tokens lack these.
REMINDER_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
]
SCOPES = READ_SCOPES + REMINDER_SCOPES  # what a sign-in asks for

_HINT = "see README › Email ingest setup"
_BLOCKED_MARKERS = ("access_denied", "admin_policy_enforced")


class GoogleAuthError(SourceAuthError):
    """Google authorisation failed or is not set up."""

    def __init__(self, reason: str):
        super().__init__(f"{reason} ({_HINT})")


def write_private_file(path: Path, text: str) -> None:
    """Atomic write: 0600 temp file in the same dir, fsync, then os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def stored_scopes(token_file: Path) -> list[str] | None:
    """The scopes recorded in a token file; None when unreadable."""
    try:
        data = json.loads(Path(token_file).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    scopes = data.get("scopes")
    if isinstance(scopes, str):
        scopes = scopes.split()
    return scopes if isinstance(scopes, list) else None


def token_scopes_ok(token_file: Path, required: list[str] = READ_SCOPES) -> bool:
    """True when the token holds every ``required`` scope and nothing outside SCOPES
    (a token with broader, unknown access is refused: least privilege)."""
    scopes = stored_scopes(token_file)
    return scopes is not None and set(required) <= set(scopes) <= set(SCOPES)


def token_has_scopes(token_file: Path, scopes: list[str]) -> bool:
    """Whether a stored token already grants ``scopes`` (e.g. the reminder ones)."""
    return token_scopes_ok(token_file, READ_SCOPES + list(scopes))


def _run_flow(credentials_file: Path):
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
        return flow.run_local_server(port=0)
    except Exception as exc:  # oauthlib/google raise varied types
        text = str(exc)
        if any(marker in text for marker in _BLOCKED_MARKERS) or type(exc).__name__ == "AccessDeniedError":
            raise GoogleAuthError(f"Google blocked authorisation: {text}") from exc
        raise


def run_flow(credentials_file: Path, login_hint: str) -> Credentials:
    """Browser sign-in; ``login_hint`` only pre-fills Google's account chooser."""
    flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
    return flow.run_local_server(port=0, login_hint=login_hint or None, timeout_seconds=180)


_REVOKE_URL = "https://oauth2.googleapis.com/revoke"


def revoke_token(token_json: str) -> None:
    """Revoke a stored token at Google; silent when it has no token.

    Raises on network/HTTP/JSON errors; callers must swallow them (FileAccountStore.remove does).
    """
    data = json.loads(token_json)
    token = data.get("refresh_token") or data.get("token") if isinstance(data, dict) else None
    if not token:
        return
    body = urllib.parse.urlencode({"token": token}).encode("ascii")
    request = urllib.request.Request(
        _REVOKE_URL, data=body, method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=10):
        pass


def _load_cached(
    token_file: Path, required: list[str]
) -> tuple[Credentials | None, str | None]:
    """Return (creds, problem). Problem is a reason the token is unusable."""
    if not token_file.is_file():
        return None, None
    if not token_scopes_ok(token_file, required):
        if token_scopes_ok(token_file, READ_SCOPES):
            return None, ("this account was connected before reminders existed; "
                          "Reconnect it in Settings to allow sending and calendar access")
        return None, (
            f"Google token {token_file} is unreadable or has the wrong scopes; "
            "delete the token file and re-run"
        )
    try:
        return Credentials.from_authorized_user_file(
            str(token_file), stored_scopes(token_file)), None
    except ValueError as exc:
        return None, f"Google token {token_file} is malformed ({exc}); delete the token file and re-run"


def load_google_credentials(
    credentials_file: Path, token_file: Path, interactive: bool = True,
    required_scopes: list[str] = READ_SCOPES,
) -> Credentials:
    """``required_scopes``: what the caller needs (fetching: the read scopes;
    reminders: also the reminder scopes). A token holding more of our scopes is fine."""
    credentials_file, token_file = Path(credentials_file), Path(token_file)

    creds, problem = _load_cached(token_file, list(required_scopes))

    if creds is not None and creds.valid:
        return creds

    if creds is not None and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as exc:
            problem = (
                f"Google token refresh failed: {exc}; "
                "delete the token file and re-run"
            )
        else:
            write_private_file(token_file, creds.to_json())
            return creds

    if not interactive:
        raise GoogleAuthError(problem or "No valid Google token and interactive login is disabled")

    if not credentials_file.is_file():
        raise GoogleAuthError(f"Google credentials file not found: {credentials_file}")

    creds = _run_flow(credentials_file)
    write_private_file(token_file, creds.to_json())
    return creds
