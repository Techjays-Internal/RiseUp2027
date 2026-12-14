from datetime import datetime, timezone

from google.oauth2.credentials import Credentials

from standup_copilot.data.google import http
from standup_copilot.data.google.calendar_source import GoogleCalendarSource
from standup_copilot.data.google.docs_transcript_reader import GoogleDocsTranscriptReader
from standup_copilot.data.google.services import (
    build_calendar_service, build_docs_service, build_gmail_service)
from tests.data.fakes_google import _Request


def test_every_google_client_has_a_socket_timeout():
    creds = Credentials(token="t")
    for build in (build_gmail_service, build_docs_service, build_calendar_service):
        service = build(creds)
        assert service._http.http.timeout == http.GOOGLE_TIMEOUT_SECONDS == 30


def test_reads_are_retried_with_backoff():
    request = _Request(result={"ok": True})
    assert http.execute_read(request) == {"ok": True}
    assert request.num_retries == http.GOOGLE_READ_RETRIES == 2


def test_docs_and_calendar_reads_use_retries():
    request = _Request(result={"tabs": []})

    class Docs:
        def documents(self):
            return self

        def get(self, **kw):
            return request

    GoogleDocsTranscriptReader(Docs()).read("doc1")
    assert request.num_retries == 2

    cal_request = _Request(result={"items": []})

    class Cal:
        def events(self):
            return self

        def list(self, **kw):
            return cal_request

    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    GoogleCalendarSource(Cal()).upcoming(now, now)
    assert cal_request.num_retries == 2


def test_sending_email_is_never_retried():
    from standup_copilot.data.google.gmail_notifier import GmailNotifier
    sent = []

    class Send:
        def execute(self, num_retries=0):
            sent.append(num_retries)
            return {}

    class Gmail:
        def users(self):
            return self

        def messages(self):
            return self

        def send(self, userId, body):
            return Send()

    GmailNotifier(Gmail(), "me@x.com").send("me@x.com", "s", "b")
    assert sent == [0]
