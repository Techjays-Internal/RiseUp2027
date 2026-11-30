"""The port for direct model calls: a conversation in, one answer out.

Use cases depend on `ChatModel`, never on a provider SDK. The adapter lives in
`runtime/llm/`. Full agents with tools do not go through this port: see
DECISIONS.md.
"""

from collections.abc import Sequence
import enum
from typing import Protocol

import pydantic

from utility_driven_rag_agent.shared import errors


class Role(enum.StrEnum):
    """Who wrote a chat message."""

    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ChatMessage(pydantic.BaseModel, frozen=True):
    """One message in a conversation."""

    role: Role
    content: str


class ChatResponse(pydantic.BaseModel, frozen=True):
    """What the model answered and what the call used."""

    text: str
    model_name: str | None
    input_tokens: int
    output_tokens: int


class EmptyResponseError(errors.AppError):
    """The model answered without writing any text."""


class ChatModel(Protocol):
    """Port: a language model that answers a conversation."""

    async def complete(self, messages: Sequence[ChatMessage]) -> ChatResponse:
        """Sends the conversation and returns the model's answer.

        Raises:
            EmptyResponseError: The model wrote no text.
        """
        ...
