"""Assistant persona on top of LLMClient (wrapper, no SDK call here)."""

from layered.llm_client import LLMClient

SYSTEM = "You are a concise internal helpdesk assistant."


class Assistant:
    def __init__(self, llm: LLMClient | None = None) -> None:
        self.llm = llm or LLMClient()
        self.history: list[dict] = []

    def ask(self, question: str) -> str:
        self.history.append({"role": "user", "content": question})
        answer = self.llm.chat(self.history, system=SYSTEM)
        self.history.append({"role": "assistant", "content": answer})
        return answer
