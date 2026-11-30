"""Notifier that emails through the Gmail API as the connected account itself."""
import base64
from email.message import EmailMessage

from standup_copilot.domain.repositories.notifier import Notifier


def _header(text: str) -> str:
    return " ".join(text.split())  # no CR/LF: a header can't be split or injected


class GmailNotifier(Notifier):
    def __init__(self, gmail_service, sender: str) -> None:
        self._gmail, self._sender = gmail_service, sender

    def send(self, to: str, subject: str, body: str) -> None:
        message = EmailMessage()
        message["From"] = _header(self._sender)
        message["To"] = _header(to)
        message["Subject"] = _header(subject)
        message.set_content(body)
        raw = base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")
        self._gmail.users().messages().send(userId="me", body={"raw": raw}).execute()
