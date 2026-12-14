"""Synthetic fakes for the Google Docs / Gmail services (no network)."""
import httplib2
from googleapiclient.errors import HttpError


def http_error(status: int) -> HttpError:
    return HttpError(resp=httplib2.Response({"status": status}), content=b"synthetic error")


class _Request:
    def __init__(self, result=None, error=None):
        self._result, self._error = result, error

    def execute(self, num_retries=0):
        self.num_retries = num_retries
        if self._error is not None:
            raise self._error
        return self._result


def para(text: str) -> dict:
    return {"paragraph": {"elements": [{"textRun": {"content": text}}]}}


def table(rows: list[list[list[str]]]) -> dict:
    """rows -> cells -> paragraph texts."""
    return {"table": {"tableRows": [
        {"tableCells": [{"content": [para(t + "\n") for t in cell]} for cell in row]}
        for row in rows
    ]}}


def tab(title: str, content: list[dict], children: list[dict] | None = None) -> dict:
    return {
        "tabProperties": {"title": title},
        "documentTab": {"body": {"content": content}},
        "childTabs": children or [],
    }


class FakeDocsService:
    def __init__(self, document: dict | None = None, error: HttpError | None = None):
        self._document, self._error = document, error
        self.calls: list[dict] = []

    def documents(self):
        return self

    def get(self, **kwargs):
        self.calls.append(kwargs)
        return _Request(self._document, self._error)


def gmail_message(msg_id: str, subject: str = "Notes: Larkspur sync",
                  body_b64: str = "", sender: str = "Gemini <gemini-notes@example.com>") -> dict:
    return {
        "id": msg_id,
        "payload": {
            "headers": [{"name": "Subject", "value": subject}, {"name": "From", "value": sender}],
            "body": {"data": body_b64},
        },
    }


class FakeGmailService:
    """users().messages().list/get(...).execute() with paging (page_size ids per page)."""

    def __init__(self, messages: list[dict], page_size: int = 2):
        self._messages = {m["id"]: m for m in messages}
        self._order = [m["id"] for m in messages]
        self._page_size = page_size
        self.list_calls: list[dict] = []
        self.get_calls: list[dict] = []

    def users(self):
        return self

    def messages(self):
        return self

    def list(self, **kwargs):
        self.list_calls.append(kwargs)
        start = int(kwargs.get("pageToken") or 0)
        ids = self._order[start:start + self._page_size]
        result = {"messages": [{"id": i} for i in ids]} if ids else {}
        if start + self._page_size < len(self._order):
            result["nextPageToken"] = str(start + self._page_size)
        return _Request(result)

    def get(self, **kwargs):
        self.get_calls.append(kwargs)
        mid = kwargs["id"]
        if mid not in self._messages:
            return _Request(error=http_error(404))
        return _Request(self._messages[mid])
