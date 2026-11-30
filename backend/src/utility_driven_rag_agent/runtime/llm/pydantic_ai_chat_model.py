"""ChatModel adapter backed by Pydantic AI's model layer."""

from collections.abc import Sequence

from pydantic_ai import direct
from pydantic_ai import messages as pai_messages
from pydantic_ai import models

from utility_driven_rag_agent.shared import llm


class PydanticAIChatModel:
    """Sends a conversation to any model Pydantic AI can reach.

    Implements `llm.ChatModel`.
    """

    def __init__(self, model: models.Model | str) -> None:
        """Initializes the adapter.

        Args:
            model: A Pydantic AI model, or a `provider:model` string such as
                `ollama:<model>`. Pass the `LLM_MODEL` setting here.
        """
        self._model = model

    async def complete(
        self, messages: Sequence[llm.ChatMessage]
    ) -> llm.ChatResponse:
        """Sends the conversation and returns the model's answer.

        Raises:
            llm.EmptyResponseError: The model wrote no text.
        """
        response = await direct.model_request(
            self._model,
            [_to_model_message(message) for message in messages],
        )
        if not response.text:
            raise llm.EmptyResponseError(
                f"Model {response.model_name!r} answered without any text."
            )
        return llm.ChatResponse(
            text=response.text,
            model_name=response.model_name,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )


def _to_model_message(message: llm.ChatMessage) -> pai_messages.ModelMessage:
    match message.role:
        case llm.Role.SYSTEM:
            return pai_messages.ModelRequest(
                parts=[pai_messages.SystemPromptPart(message.content)]
            )
        case llm.Role.USER:
            return pai_messages.ModelRequest(
                parts=[pai_messages.UserPromptPart(message.content)]
            )
        case llm.Role.ASSISTANT:
            return pai_messages.ModelResponse(
                parts=[pai_messages.TextPart(message.content)]
            )
