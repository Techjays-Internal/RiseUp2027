"""Service layer: keeps history and cleans up answers."""

from layered.core import Engine


class Assistant:
    def __init__(self, engine: Engine | None = None) -> None:
        self.engine = engine or Engine()
        self.history: list[dict] = []

    def answer(self, question: str) -> str:
        reply = self.engine.run(question.strip(), self.history).strip()
        self.history += [
            {"role": "user", "content": question.strip()},
            {"role": "assistant", "content": reply},
        ]
        return reply
