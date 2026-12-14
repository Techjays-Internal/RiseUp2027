"""Entry point: top wrapper."""

from layered.service import Assistant

_assistant = Assistant()


def handle(text: str) -> str:
    return _assistant.answer(text)


if __name__ == "__main__":
    print(handle("Name one benefit of layered code."))
