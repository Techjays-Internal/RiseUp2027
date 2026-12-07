"""Port: deliver a message to the owner (email to themselves)."""
from abc import ABC, abstractmethod


class Notifier(ABC):
    @abstractmethod
    def send(self, to: str, subject: str, body: str) -> None:
        """Deliver a plain-text message; raise on failure (nothing is retried here)."""
