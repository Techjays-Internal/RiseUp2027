"""The adapter is tested against Pydantic AI's fake models: no network."""

from pydantic_ai import messages as pai_messages
from pydantic_ai.models import function as function_model
from pydantic_ai.models import test as test_model
import pytest

from utility_driven_rag_agent.runtime.llm import pydantic_ai_chat_model
from utility_driven_rag_agent.shared import llm

_HELLO = [llm.ChatMessage(role=llm.Role.USER, content="hello")]


def _kind_and_content(part: object) -> tuple[str, object]:
    assert isinstance(
        part,
        pai_messages.SystemPromptPart
        | pai_messages.UserPromptPart
        | pai_messages.TextPart,
    )
    return part.part_kind, part.content


async def test_complete_returns_the_text_the_model_wrote():
    model = pydantic_ai_chat_model.PydanticAIChatModel(
        test_model.TestModel(custom_output_text="hi there")
    )

    response = await model.complete(_HELLO)

    assert response.text == "hi there"


async def test_complete_reports_the_model_name_and_token_usage():
    model = pydantic_ai_chat_model.PydanticAIChatModel(test_model.TestModel())

    response = await model.complete(_HELLO)

    assert response.model_name == "test"
    assert response.input_tokens > 0
    assert response.output_tokens > 0


async def test_complete_accepts_a_model_string_like_the_llm_model_setting():
    model = pydantic_ai_chat_model.PydanticAIChatModel("test")

    response = await model.complete(_HELLO)

    assert response.text


async def test_complete_sends_every_message_in_order_with_its_role():
    seen: list[pai_messages.ModelMessage] = []

    def record(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        seen.extend(messages)
        return pai_messages.ModelResponse(parts=[pai_messages.TextPart("ok")])

    model = pydantic_ai_chat_model.PydanticAIChatModel(
        function_model.FunctionModel(record)
    )

    await model.complete(
        [
            llm.ChatMessage(role=llm.Role.SYSTEM, content="be brief"),
            llm.ChatMessage(role=llm.Role.USER, content="hi"),
            llm.ChatMessage(role=llm.Role.ASSISTANT, content="hello"),
            llm.ChatMessage(role=llm.Role.USER, content="again"),
        ]
    )

    sent = [
        _kind_and_content(part) for message in seen for part in message.parts
    ]
    assert sent == [
        ("system-prompt", "be brief"),
        ("user-prompt", "hi"),
        ("text", "hello"),
        ("user-prompt", "again"),
    ]


async def test_complete_raises_when_the_model_writes_no_text():
    def think_only(
        messages: list[pai_messages.ModelMessage],
        info: function_model.AgentInfo,
    ) -> pai_messages.ModelResponse:
        return pai_messages.ModelResponse(
            parts=[pai_messages.ThinkingPart("hmm")]
        )

    model = pydantic_ai_chat_model.PydanticAIChatModel(
        function_model.FunctionModel(think_only)
    )

    with pytest.raises(llm.EmptyResponseError):
        await model.complete(_HELLO)
