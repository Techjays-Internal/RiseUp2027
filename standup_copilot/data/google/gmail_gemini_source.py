"""TranscriptSource over Gmail: Gemini "Notes by Gemini" emails -> Transcript tab."""
import base64
import re
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone

import httplib2
from google.auth.exceptions import RefreshError, TransportError
from googleapiclient.errors import HttpError

from standup_copilot.data.google.http import execute_read
from standup_copilot.data.google.credentials import GoogleAuthError
from standup_copilot.data.google.docs_transcript_reader import (
    DocAccessError,
    GoogleDocsTranscriptReader,
)
from standup_copilot.domain.entities.meeting_transcript import (
    FetchProblem,
    FetchResult,
    MeetingTranscript,
)
from standup_copilot.domain.repositories.transcript_source import TranscriptSource

_SUBJECT_RE = re.compile(
    r"^Notes:\s*[“\"](?P<title>.+?)[”\"]\s+"
    r"(?P<date>[A-Z][a-z]{2,8} \d{1,2}, \d{4})$"
)
_DOC_RE = re.compile(r"https://docs\.google\.com/document/(?:u/\d+/)?d/([A-Za-z0-9_-]+)")
_QUERY = "from:gemini-notes@google.com subject:Notes after:{since:%Y/%m/%d}"


_RATE_LIMIT_MARKERS = (b"rateLimitExceeded", b"userRateLimitExceeded")


def _http_kind(exc: HttpError) -> str:
    status = int(exc.resp.status)
    if status == 429 or status >= 500:
        return "unavailable"
    if status == 403:
        # Gmail reports per-user rate limits as 403 too: those are transient
        content = exc.content if isinstance(exc.content, bytes) else b""
        if any(m in content for m in _RATE_LIMIT_MARKERS):
            return "unavailable"
        return "no_access"
    return "unparseable"


def _kind(exc: Exception) -> str:
    """FetchProblem kind for a per-message error (auth errors never get here)."""
    if isinstance(exc, DocAccessError):
        return "no_access"
    if isinstance(exc, HttpError):
        return _http_kind(exc)
    # OSError covers offline, socket.timeout/TimeoutError, ConnectionError, ssl.SSLError
    if isinstance(exc, (OSError, httplib2.HttpLib2Error)):
        return "unavailable"
    return "unparseable"


def _auth_error(exc: Exception) -> GoogleAuthError:
    return GoogleAuthError(f"Google authorisation failed: {type(exc).__name__}: {exc}")


def _decode(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def _find_body(payload: dict, mime: str) -> str | None:
    """First part of the given mime type (recursing into multipart/*), decoded."""
    if payload.get("mimeType") == mime:
        data = payload.get("body", {}).get("data")
        if data:
            return _decode(data)
    for part in payload.get("parts", []):
        found = _find_body(part, mime)
        if found is not None:
            return found
    return None


def _subject(message: dict) -> str:
    for h in message.get("payload", {}).get("headers", []):
        if h.get("name", "").lower() == "subject":
            return h.get("value", "")
    return ""


def _parse_subject(subject: str) -> tuple[str, date] | None:
    m = _SUBJECT_RE.match(subject.replace("\u00a0", " ").replace("\u202f", " ").strip())
    if m is None:
        return None
    text = re.sub(r"^Sept\b", "Sep", m["date"])
    for fmt in ("%b %d, %Y", "%B %d, %Y"):
        try:
            return m["title"], datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _email_time(message: dict) -> datetime | None:
    try:
        return datetime.fromtimestamp(int(message["internalDate"]) / 1000, tz=timezone.utc)
    except (KeyError, ValueError, TypeError):
        return None


def _doc_id(message: dict) -> str | None:
    payload = message.get("payload", {})
    for mime in ("text/html", "text/plain"):
        body = _find_body(payload, mime)
        if body is not None:
            m = _DOC_RE.search(body)
            if m:
                return m.group(1)
    return None


class GmailGeminiNotesSource(TranscriptSource):
    """Per-message errors become FetchProblems:

    * Gmail 404 -> omitted by ``fetch_ids`` (deleted email), unparseable in ``fetch_new``.
    * HTTP 403 -> no_access (unless it is a rate limit); other 4xx -> unparseable.
    * HTTP 429/5xx, OSError (offline, timeouts, SSL), httplib2 errors -> unavailable.
    * ``RefreshError``/``TransportError`` from google-auth -> ``GoogleAuthError``
      for the whole call (the token is unusable; the run must stop).

    ``title_predicate`` (optional) drops emails whose subject title fails it
    before their Doc is read; their ids are listed in ``FetchResult.filtered_ids``.
    """

    def __init__(
        self,
        gmail_service,
        reader: GoogleDocsTranscriptReader,
        user_id: str = "me",
        title_predicate: Callable[[str], bool] | None = None,
    ):
        self._gmail = gmail_service
        self._reader = reader
        self._user = user_id
        self._title_ok = title_predicate

    def fetch_new(self, since: date, exclude_ids: set[str]) -> FetchResult:
        """Gmail resolves ``after:`` in an unspecified time zone, so the query
        uses ``since - 1 day`` as a cushion. The overlap is harmless: callers
        dedupe via ``exclude_ids`` and the ingest ledger."""
        try:
            listed = self._list_ids(since - timedelta(days=1))
            ids = [i for i in listed if i not in exclude_ids]
            return self._process(ids, skip_missing=False)
        except (RefreshError, TransportError) as exc:
            raise _auth_error(exc) from exc

    def fetch_ids(self, ids: set[str]) -> FetchResult:
        try:
            return self._process(sorted(ids), skip_missing=True)
        except (RefreshError, TransportError) as exc:
            raise _auth_error(exc) from exc

    def _list_ids(self, since: date) -> list[str]:
        ids: list[str] = []
        token = None
        while True:
            kwargs = {"userId": self._user, "q": _QUERY.format(since=since)}
            if token:
                kwargs["pageToken"] = token
            resp = execute_read(self._gmail.users().messages().list(**kwargs))
            ids.extend(m["id"] for m in resp.get("messages", []))
            token = resp.get("nextPageToken")
            if not token:
                return ids

    def _process(self, ids: list[str], skip_missing: bool) -> FetchResult:
        transcripts: list[MeetingTranscript] = []
        problems: list[FetchProblem] = []
        filtered: list[str] = []
        for mid in ids:
            try:
                message = execute_read(self._gmail.users().messages().get(
                    userId=self._user, id=mid, format="full"))
            except (RefreshError, TransportError):
                raise
            except Exception as exc:  # one bad message must not sink the batch
                if (skip_missing and isinstance(exc, HttpError)
                        and int(exc.resp.status) == 404):
                    continue
                problems.append(self._problem(mid, "", None, None, _kind(exc), exc))
                continue
            outcome = self._build_safe(mid, message)
            if outcome is None:
                filtered.append(mid)
            elif isinstance(outcome, MeetingTranscript):
                transcripts.append(outcome)
            else:
                problems.append(outcome)
        transcripts.sort(key=lambda t: (t.meeting_date, t.email_time))
        return FetchResult(transcripts=transcripts, problems=problems, filtered_ids=filtered)

    def _build_safe(self, mid: str, message: dict) -> MeetingTranscript | FetchProblem | None:
        """None when the title filter drops the email."""
        try:
            return self._build(mid, message)
        except (RefreshError, TransportError):
            raise
        except Exception as exc:  # e.g. malformed base64 body
            parsed = _parse_subject(_subject(message))
            title, mdate = parsed if parsed else ("", None)
            return self._problem(mid, title, mdate, _email_time(message), _kind(exc), exc)

    def _build(self, mid: str, message: dict) -> MeetingTranscript | FetchProblem | None:
        email_time = _email_time(message)
        parsed = _parse_subject(_subject(message))
        title, mdate = parsed if parsed else ("", None)
        if parsed is None:
            return self._problem(mid, title, mdate, email_time, "unparseable",
                                 "subject does not match 'Notes: \"<title>\" <Mon D, YYYY>'")
        if self._title_ok is not None and not self._title_ok(title):
            return None  # never read the Doc of a meeting the user filtered out
        doc_id = _doc_id(message)
        if doc_id is None or email_time is None:
            reason = "no Google Doc link in email body" if doc_id is None else "missing internalDate"
            return self._problem(mid, title, mdate, email_time, "unparseable", reason)
        try:
            text = self._reader.read(doc_id)
        except (RefreshError, TransportError):
            raise
        except Exception as exc:
            return self._problem(mid, title, mdate, email_time, _kind(exc), exc)
        if text is None:
            return self._problem(mid, title, mdate, email_time, "no_transcript",
                                 "Doc has no Transcript tab or it is empty")
        return MeetingTranscript(
            source_id=mid, meeting_title=title, meeting_date=mdate,
            email_time=email_time, transcript=text,
            doc_url=f"https://docs.google.com/document/d/{doc_id}",
        )

    @staticmethod
    def _problem(mid, title, mdate, email_time, kind, reason) -> FetchProblem:
        if isinstance(reason, Exception):
            reason = f"{type(reason).__name__}: {reason}"
        return FetchProblem(source_id=mid, meeting_title=title, meeting_date=mdate,
                            email_time=email_time, kind=kind, reason=reason)
