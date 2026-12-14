"""Engine: builds the message list and delegates to the transport."""

from layered.transport import ClaudeTransport

SYSTEM = "You are a concise assistant."


class Engine:
    def __init__(self, transport: ClaudeTransport | None = None) -> None:
        self.transport = transport or ClaudeTransport()

    def run(self, prompt: str, history: list[dict] | None = None) -> str:
        messages = list(history or []) + [{"role": "user", "content": prompt}]
        return self.transport.send(SYSTEM, messages)
