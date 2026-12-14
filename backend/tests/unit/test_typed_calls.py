"""One typed model call: every attempt it makes is counted."""

import asyncio

import pydantic
import pydantic_ai
from pydantic_ai import messages as pai_messages
from pydantic_ai.models import function as function_models

from utility_driven_rag_agent.gathering.infrastructure import typed_calls

_JSON = pydantic_ai.ModelProfile(supports_json_schema_output=True)
_NOT_THE_FORM = "{}"
_GOOD = '{"word": "yes"}'


class Form(pydantic.BaseModel):
    word: str


class Scripted:
    """A model that gives these answers in turn. None: it never answers."""

    def __init__(self, *answers: str | None) -> None:
        self._left = list(answers)
        self.asked = 0
        self.model = function_models.FunctionModel(self._answer, profile=_JSON)

    async def _answer(
        self,
        messages: list[pai_messages.ModelMessage],
        info: function_models.AgentInfo,
    ) -> pai_messages.ModelResponse:
        self.asked += 1
        text = self._left.pop(0)
        if text is None:
            await asyncio.sleep(30)
            text = _GOOD
        return pai_messages.ModelResponse(parts=[pai_messages.TextPart(text)])


async def _call(
    scripted: Scripted, *, attempts: int, seconds: float = 5.0
) -> typed_calls.Called:
    return await typed_calls.call(
        scripted.model,
        Form,
        name="probe",
        system="Answer in the form.",
        prompt="Say yes.",
        max_tokens=50,
        seconds=seconds,
        attempts=attempts,
    )


async def test_a_first_answer_of_the_form_is_one_request():
    scripted = Scripted(_GOOD)

    called = await _call(scripted, attempts=3)

    assert called.output == Form(word="yes")
    assert (called.requests, scripted.asked) == (1, 1)
    assert called.step.arguments == {"attempts_allowed": 3, "attempts": 1}


async def test_an_answer_asked_for_again_is_two_requests():
    scripted = Scripted(_NOT_THE_FORM, _GOOD)

    called = await _call(scripted, attempts=3)

    assert called.output == Form(word="yes")
    assert (called.requests, scripted.asked) == (2, 2)


async def test_one_attempt_means_the_model_is_asked_once():
    scripted = Scripted(_NOT_THE_FORM, _GOOD)

    called = await _call(scripted, attempts=1)

    assert called.output is None
    assert (called.requests, scripted.asked) == (1, 1)
    assert called.step.note == "the model call failed"


async def test_never_more_requests_than_the_attempts_allowed():
    for attempts in (1, 2, 3):
        scripted = Scripted(*[_NOT_THE_FORM] * 5)

        called = await _call(scripted, attempts=attempts)

        assert called.output is None
        assert (called.requests, scripted.asked) == (attempts, attempts)


async def test_an_attempt_that_timed_out_is_still_a_request():
    # The first answer does not fit the form. The second attempt is
    # sent and never answered. Both were requests.
    scripted = Scripted(_NOT_THE_FORM, None)

    called = await _call(scripted, attempts=3, seconds=0.3)

    assert called.output is None
    assert scripted.asked == 2
    assert called.requests == 2
    assert called.step.arguments == {"attempts_allowed": 3, "attempts": 2}


async def test_a_first_attempt_that_timed_out_is_one_request():
    scripted = Scripted(None)

    called = await _call(scripted, attempts=3, seconds=0.3)

    assert called.output is None
    assert (called.requests, scripted.asked) == (1, 1)
