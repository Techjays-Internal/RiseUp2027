import base64
from datetime import date, datetime, timezone

from standup_copilot.data.google.docs_transcript_reader import (
    DocAccessError,
    GoogleDocsTranscriptReader,
)
from standup_copilot.data.google.gmail_gemini_source import GmailGeminiNotesSource
from standup_copilot.domain.repositories.transcript_source import TranscriptSource
from tests.data.fakes_google import FakeGmailService, http_error


def _b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _part(mime: str, text: str) -> dict:
    return {"mimeType": mime, "body": {"data": _b64(text)}}


def make_message(msg_id, subject, html, internal_ms, plain=None) -> dict:
    parts = []
    if plain is not None:
        parts.append(_part("text/plain", plain))
    if html is not None:
        parts.append(_part("text/html", html))
    return {
        "id": msg_id,
        "internalDate": str(internal_ms),
        "payload": {
            "mimeType": "multipart/mixed",
            "headers": [{"name": "Subject", "value": subject}],
            "parts": [{"mimeType": "multipart/alternative", "parts": parts}],
        },
    }


def _link(doc_id: str) -> str:
    return f'<a href="https://docs.google.com/document/d/{doc_id}/edit?tab=t.0">Notes</a>'


class StubReader:
    def __init__(self, texts: dict, errors: dict | None = None):
        self.texts, self.errors = texts, errors or {}

    def read(self, doc_id):
        if doc_id in self.errors:
            raise self.errors[doc_id]
        return self.texts.get(doc_id)


def _source(messages, texts=None, errors=None, page_size=2):
    gmail = FakeGmailService(messages, page_size=page_size)
    reader = StubReader(texts or {}, errors)
    return GmailGeminiNotesSource(gmail, reader), gmail


MS = 1_764_547_200_000  # 2025-12-01 00:00:00 UTC
SINCE = date(2026, 11, 24)


def test_is_transcript_source():
    src, _ = _source([])
    assert isinstance(src, TranscriptSource)


def test_parses_subject_curly_and_straight_quotes():
    msgs = [
        make_message("a", "Notes: “Larkspur sync” Nov 24, 2026", _link("DOCa"), MS),
        make_message("b", 'Notes: "Larkspur retro" Nov 5, 2026', _link("DOCb"), MS + 1),
    ]
    src, _ = _source(msgs, {"DOCa": "t1", "DOCb": "t2"})
    res = src.fetch_new(SINCE, set())
    by_id = {t.source_id: t for t in res.transcripts}
    assert by_id["a"].meeting_title == "Larkspur sync"
    assert by_id["a"].meeting_date == date(2026, 11, 24)
    assert by_id["b"].meeting_title == "Larkspur retro"
    assert by_id["b"].meeting_date == date(2026, 11, 5)
    assert by_id["a"].email_time == datetime.fromtimestamp(MS / 1000, tz=timezone.utc)
    assert res.problems == []


def test_extracts_doc_id_from_html():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', _link("Doc_id-1"), MS)]
    src, _ = _source(msgs, {"Doc_id-1": "hello"})
    t = src.fetch_new(SINCE, set()).transcripts[0]
    assert t.transcript == "hello"
    assert t.doc_url == "https://docs.google.com/document/d/Doc_id-1"


def test_falls_back_to_plain_text_part():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', None, MS,
                         plain="see https://docs.google.com/document/d/PLAIN1/edit")]
    src, _ = _source(msgs, {"PLAIN1": "txt"})
    assert src.fetch_new(SINCE, set()).transcripts[0].transcript == "txt"


def test_paging_follows_next_page_token():
    msgs = [make_message(str(i), f'Notes: "M{i}" Nov 24, 2026', _link(f"D{i}"), MS + i)
            for i in range(5)]
    src, gmail = _source(msgs, {f"D{i}": f"t{i}" for i in range(5)}, page_size=2)
    res = src.fetch_new(SINCE, set())
    assert len(res.transcripts) == 5
    assert len(gmail.list_calls) == 3


def test_exclude_ids_not_fetched():
    msgs = [make_message(str(i), f'Notes: "M{i}" Nov 24, 2026', _link(f"D{i}"), MS + i)
            for i in range(3)]
    src, _ = _source(msgs, {f"D{i}": "t" for i in range(3)})
    res = src.fetch_new(SINCE, {"1"})
    assert {t.source_id for t in res.transcripts} == {"0", "2"}


def test_fetch_ids_fetches_specific_messages():
    msgs = [make_message(str(i), f'Notes: "M{i}" Nov 24, 2026', _link(f"D{i}"), MS + i)
            for i in range(3)]
    src, gmail = _source(msgs, {f"D{i}": "t" for i in range(3)})
    res = src.fetch_ids({"0", "2"})
    assert {t.source_id for t in res.transcripts} == {"0", "2"}
    assert gmail.list_calls == []


def test_fetch_ids_omits_missing_ids():
    msgs = [make_message("0", 'Notes: "M" Nov 24, 2026', _link("D0"), MS)]
    src, _ = _source(msgs, {"D0": "t"})
    res = src.fetch_ids({"0", "gone"})
    assert [t.source_id for t in res.transcripts] == ["0"]
    assert res.problems == []


def test_fetch_ids_other_http_error_becomes_problem():
    class Boom(FakeGmailService):
        def get(self, **kw):
            from tests.data.fakes_google import _Request
            return _Request(error=http_error(400))

    reader = StubReader({})
    src = GmailGeminiNotesSource(Boom([]), reader)
    res = src.fetch_ids({"x"})
    assert res.transcripts == []
    p = res.problems[0]
    assert p.kind == "unparseable" and p.source_id == "x" and p.meeting_title == ""
    assert p.reason.startswith("HttpError:")


def test_no_transcript_becomes_problem():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', _link("D"), MS)]
    src, _ = _source(msgs, {})
    res = src.fetch_new(SINCE, set())
    assert res.transcripts == []
    p = res.problems[0]
    assert p.kind == "no_transcript" and p.meeting_title == "X"
    assert p.meeting_date == date(2026, 11, 24)


def test_doc_access_error_becomes_problem():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', _link("D"), MS)]
    src, _ = _source(msgs, errors={"D": DocAccessError("D", 403)})
    res = src.fetch_new(SINCE, set())
    assert res.problems[0].kind == "no_access"


def test_bad_subject_becomes_unparseable_problem():
    msgs = [make_message("a", "Notes: Larkspur sync", _link("D"), MS)]
    src, _ = _source(msgs, {"D": "t"})
    res = src.fetch_new(SINCE, set())
    assert res.transcripts == []
    p = res.problems[0]
    assert p.kind == "unparseable" and p.source_id == "a"
    assert p.email_time is not None and p.meeting_date is None


def test_missing_doc_link_becomes_unparseable_problem():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', "<p>no link</p>", MS)]
    src, _ = _source(msgs)
    p = src.fetch_new(SINCE, set()).problems[0]
    assert p.kind == "unparseable" and p.meeting_title == "X"


def test_results_sorted_oldest_first():
    msgs = [
        make_message("late", 'Notes: "B" Nov 25, 2026', _link("D1"), MS),
        make_message("early2", 'Notes: "A" Nov 24, 2026', _link("D2"), MS + 5),
        make_message("early1", 'Notes: "A" Nov 24, 2026', _link("D3"), MS + 1),
    ]
    src, _ = _source(msgs, {"D1": "t", "D2": "t", "D3": "t"})
    ids = [t.source_id for t in src.fetch_new(SINCE, set()).transcripts]
    assert ids == ["early1", "early2", "late"]


def test_query_contains_sender_subject_and_after_date():
    src, gmail = _source([])
    src.fetch_new(date(2026, 11, 24), set())
    assert gmail.list_calls[0]["q"] == (
        "from:gemini-notes@google.com subject:Notes after:2026/11/23"
    )
    assert gmail.list_calls[0]["userId"] == "me"


def test_works_with_real_reader_type():
    src = GmailGeminiNotesSource(FakeGmailService([]), GoogleDocsTranscriptReader(None))
    assert src.fetch_new(SINCE, set()).transcripts == []


def test_bad_base64_becomes_problem_others_still_returned():
    bad = make_message("bad", 'Notes: "X" Nov 24, 2026', _link("D"), MS)
    bad["payload"]["parts"][0]["parts"] = [
        {"mimeType": "text/html", "body": {"data": "abcde"}}  # length 1 mod 4
    ]
    good = make_message("ok", 'Notes: "Y" Nov 24, 2026', _link("D2"), MS + 1)
    src, _ = _source([bad, good], {"D2": "t"})
    res = src.fetch_new(SINCE, set())
    assert [t.source_id for t in res.transcripts] == ["ok"]
    p = res.problems[0]
    assert p.source_id == "bad" and p.kind == "unparseable"
    assert p.meeting_title == "X" and p.meeting_date == date(2026, 11, 24)


def _one(subject):
    src, _ = _source([make_message("a", subject, _link("D"), MS)], {"D": "t"})
    return src.fetch_new(SINCE, set())


def test_subject_nbsp_between_month_and_day():
    res = _one('Notes: "X" Nov\u00a024, 2026')
    assert res.transcripts[0].meeting_date == date(2026, 11, 24)
    res = _one('Notes: "X" Nov\u202f24, 2026')
    assert res.transcripts[0].meeting_date == date(2026, 11, 24)


def test_subject_full_month_and_sept():
    assert _one('Notes: "X" September 5, 2026').transcripts[0].meeting_date == date(2026, 9, 5)
    assert _one('Notes: "X" Sept 5, 2026').transcripts[0].meeting_date == date(2026, 9, 5)


def test_reply_and_forward_subjects_unparseable():
    for prefix in ("Re: ", "Fwd: "):
        res = _one(prefix + 'Notes: "X" Nov 24, 2026')
        assert res.transcripts == [] and res.problems[0].kind == "unparseable"


def test_account_scoped_doc_link():
    html = '<a href="https://docs.google.com/document/u/0/d/SCOPED1/edit">n</a>'
    src, _ = _source([make_message("a", 'Notes: "X" Nov 24, 2026', html, MS)], {"SCOPED1": "t"})
    assert src.fetch_new(SINCE, set()).transcripts[0].transcript == "t"


def test_get_error_in_fetch_new_becomes_problem_others_returned():
    from tests.data.fakes_google import _Request

    class FlakyGmail(FakeGmailService):
        def get(self, **kw):
            if kw["id"] == "1":
                return _Request(error=http_error(400))
            return super().get(**kw)

    msgs = [make_message(str(i), f'Notes: "M{i}" Nov 24, 2026', _link(f"D{i}"), MS + i)
            for i in range(3)]
    src = GmailGeminiNotesSource(FlakyGmail(msgs), StubReader({f"D{i}": "t" for i in range(3)}))
    res = src.fetch_new(SINCE, set())
    assert {t.source_id for t in res.transcripts} == {"0", "2"}
    assert res.problems[0].source_id == "1" and res.problems[0].kind == "unparseable"


def test_excluded_ids_never_reach_get():
    msgs = [make_message(str(i), f'Notes: "M{i}" Nov 24, 2026', _link(f"D{i}"), MS + i)
            for i in range(3)]
    src, gmail = _source(msgs, {f"D{i}": "t" for i in range(3)})
    src.fetch_new(SINCE, {"1"})
    assert sorted(c["id"] for c in gmail.get_calls) == ["0", "2"]


# --- final fix wave: outage classification, auth, title predicate ---------------

import socket  # noqa: E402
import ssl  # noqa: E402

import httplib2  # noqa: E402
import pytest  # noqa: E402
from google.auth.exceptions import RefreshError, TransportError  # noqa: E402

from standup_copilot.data.google.credentials import GoogleAuthError  # noqa: E402
from standup_copilot.domain.repositories.transcript_source import (  # noqa: E402
    SourceAuthError,
)
from tests.data.fakes_google import _Request  # noqa: E402


class GetFails(FakeGmailService):
    def __init__(self, messages, error, fail_id="x"):
        super().__init__(messages)
        self.error, self.fail_id = error, fail_id

    def get(self, **kw):
        if kw["id"] == self.fail_id:
            self.get_calls.append(kw)
            return _Request(error=self.error)
        return super().get(**kw)


@pytest.mark.parametrize("error, kind", [
    (http_error(403), "no_access"),
    (http_error(400), "unparseable"),
    (http_error(401), "unparseable"),
    (http_error(429), "unavailable"),
    (http_error(500), "unavailable"),
    (http_error(503), "unavailable"),
    (OSError("Network is unreachable"), "unavailable"),
    (ConnectionResetError("reset"), "unavailable"),
    (socket.timeout("timed out"), "unavailable"),
    (TimeoutError("timed out"), "unavailable"),
    (ssl.SSLError("bad record mac"), "unavailable"),
    (httplib2.ServerNotFoundError("Unable to find the server"), "unavailable"),
    (ValueError("weird"), "unparseable"),
])
def test_get_errors_classified(error, kind):
    src = GmailGeminiNotesSource(GetFails([], error), StubReader({}))
    p = src.fetch_ids({"x"}).problems[0]
    assert (p.source_id, p.kind) == ("x", kind)
    assert p.reason


def test_get_404_omitted_by_fetch_ids_unparseable_in_fetch_new():
    src = GmailGeminiNotesSource(GetFails([], http_error(404)), StubReader({}))
    assert src.fetch_ids({"x"}).problems == []


def test_offline_fetch_ids_every_id_unavailable():
    class Offline(FakeGmailService):
        def get(self, **kw):
            return _Request(error=OSError("[Errno 51] Network is unreachable"))

    res = GmailGeminiNotesSource(Offline([]), StubReader({})).fetch_ids({"a", "b"})
    assert sorted((p.source_id, p.kind) for p in res.problems) == [
        ("a", "unavailable"), ("b", "unavailable")]


@pytest.mark.parametrize("error, kind", [
    (http_error(503), "unavailable"),
    (http_error(429), "unavailable"),
    (OSError("offline"), "unavailable"),
    (http_error(400), "unparseable"),
    (DocAccessError("D", 403), "no_access"),
])
def test_docs_errors_inside_fetch_new_classified(error, kind):
    msgs = [make_message("a", 'Notes: "Larkspur Standup" Nov 24, 2026', _link("D"), MS)]
    src, _ = _source(msgs, errors={"D": error})
    p = src.fetch_new(SINCE, set()).problems[0]
    assert p.kind == kind
    assert p.meeting_title == "Larkspur Standup" and p.meeting_date == date(2026, 11, 24)
    assert p.email_time is not None


@pytest.mark.parametrize("error", [RefreshError("invalid_grant"), TransportError("dns")])
def test_auth_errors_during_get_raise_google_auth_error(error):
    src = GmailGeminiNotesSource(GetFails([], error), StubReader({}))
    with pytest.raises(GoogleAuthError) as info:
        src.fetch_ids({"x"})
    assert isinstance(info.value, SourceAuthError)


def test_refresh_error_during_docs_read_raises_google_auth_error():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', _link("D"), MS)]
    src, _ = _source(msgs, errors={"D": RefreshError("invalid_grant")})
    with pytest.raises(GoogleAuthError):
        src.fetch_new(SINCE, set())


def test_refresh_error_during_list_raises_google_auth_error():
    class ListFails(FakeGmailService):
        def list(self, **kw):
            return _Request(error=RefreshError("invalid_grant"))

    with pytest.raises(GoogleAuthError):
        GmailGeminiNotesSource(ListFails([]), StubReader({})).fetch_new(SINCE, set())


class CountingReader(StubReader):
    def __init__(self, texts):
        super().__init__(texts)
        self.reads = []

    def read(self, doc_id):
        self.reads.append(doc_id)
        return super().read(doc_id)


def test_title_predicate_skips_doc_read_and_lists_filtered_ids():
    msgs = [
        make_message("s", 'Notes: "Larkspur Standup" Nov 24, 2026', _link("DS"), MS),
        make_message("o", 'Notes: "Friday Social" Nov 24, 2026', _link("DO"), MS + 1),
    ]
    reader = CountingReader({"DS": "t", "DO": "t"})
    src = GmailGeminiNotesSource(FakeGmailService(msgs), reader,
                                 title_predicate=lambda t: "standup" in t.lower())
    res = src.fetch_new(SINCE, set())
    assert [t.source_id for t in res.transcripts] == ["s"]
    assert res.problems == [] and res.filtered_ids == ["o"]
    assert reader.reads == ["DS"]
    assert src.fetch_ids({"o"}).filtered_ids == ["o"]


def test_no_title_predicate_reads_everything():
    msgs = [make_message("o", 'Notes: "Friday Social" Nov 24, 2026', _link("DO"), MS)]
    src, _ = _source(msgs, {"DO": "t"})
    res = src.fetch_new(SINCE, set())
    assert [t.source_id for t in res.transcripts] == ["o"] and res.filtered_ids == []


def test_transcript_carries_doc_id():
    msgs = [make_message("a", 'Notes: "X" Nov 24, 2026', _link("DOC_9"), MS)]
    src, _ = _source(msgs, {"DOC_9": "t"})
    assert src.fetch_new(SINCE, set()).transcripts[0].doc_id == "DOC_9"


def test_gmail_403_rate_limit_is_unavailable():
    from googleapiclient.errors import HttpError
    err = HttpError(resp=httplib2.Response({"status": 403}),
                    content=b'{"error": {"errors": [{"reason": "userRateLimitExceeded"}]}}')
    src = GmailGeminiNotesSource(GetFails([], err), StubReader({}))
    assert src.fetch_ids({"x"}).problems[0].kind == "unavailable"
