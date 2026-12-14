"""Request handler (wrapper of the wrapper)."""

import sys

from layered.assistant import Assistant

_assistant: Assistant | None = None


def handle(question: str, assistant: Assistant | None = None) -> str:
    global _assistant
    if assistant is None:
        _assistant = _assistant or Assistant()
        assistant = _assistant
    return assistant.ask(question.strip())


if __name__ == "__main__":
    print(handle(" ".join(sys.argv[1:]) or "How do I reset my VPN password?"))
