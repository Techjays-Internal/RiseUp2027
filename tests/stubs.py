"""Shared stub chat model for offline graph/CLI tests."""

from typing import Any, Optional

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from scheme_agent.graph import ProfileUpdate


class StubLLM(BaseChatModel):
    """Returns a canned ProfileUpdate for structured calls and canned text otherwise.

    Records every message list it is invoked with in `seen`.
    """

    update: ProfileUpdate = ProfileUpdate()
    text: str = "stub answer"
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "stub"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(list(messages))
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=self.text))])

    def with_structured_output(self, schema: Any, **kwargs: Any):
        update, seen = self.update, self.seen

        class _Runnable:
            def invoke(self, _input, config: Optional[dict] = None):
                seen.append(list(_input))
                return update

        return _Runnable()
