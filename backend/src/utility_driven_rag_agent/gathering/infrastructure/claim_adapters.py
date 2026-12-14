"""The compiler's two model calls, on Pydantic AI.

Each call is one typed answer with no tools. A model that fails, times
out or keeps answering in a wrong shape gives no answer and an error
text. What the attempts used is recorded either way.
"""

from collections.abc import Sequence
import time
from typing import Any

import pydantic_ai
from pydantic_ai import exceptions
from pydantic_ai import messages as pai_messages
from pydantic_ai.models import test as test_models

from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.infrastructure import agents

# How long one mail may take, retries included.
CALL_SECONDS = 180.0

_FAKE_EXTRACTION = extraction.RawExtraction(claims=[], aliases=[])
_FAKE_LINKS = extraction.RawLinks(replaces=[], withdraws=[])


def _settings(max_tokens: int) -> Any:
    # The agents' settings: fixed seed, no sampling, thinking off.
    return {
        "temperature": 0,
        "seed": 0,
        "max_tokens": max_tokens,
        "thinking": False,
    }


def build_models(llm_model: str, ollama_base_url: str) -> tuple[Any, Any, str]:
    """Builds the compiler's models from the `LLM_MODEL` setting.

    The same model as the agents use. Only the fake differs: it answers
    with no facts and no links.

    Returns:
        The extracting model, the linking model, and the name to report.
    """
    model, _, name = agents.build_models(llm_model, ollama_base_url)
    if llm_model != "test":
        return model, model, name
    profile = pydantic_ai.ModelProfile(supports_json_schema_output=True)
    return (
        test_models.TestModel(
            custom_output_text=_FAKE_EXTRACTION.model_dump_json(),
            profile=profile,
        ),
        test_models.TestModel(
            custom_output_text=_FAKE_LINKS.model_dump_json(), profile=profile
        ),
        name,
    )


def _failed(
    name: str,
    started: float,
    seen: Sequence[pai_messages.ModelMessage],
    problem: Exception,
) -> extraction.ModelCall:
    """The record of a call that gave no answer, with what it still used."""
    replies = [
        message
        for message in seen
        if isinstance(message, pai_messages.ModelResponse)
    ]
    return extraction.ModelCall(
        name=name,
        # A call that failed before any reply still made one attempt.
        requests=max(1, len(replies)),
        input_tokens=sum(reply.usage.input_tokens or 0 for reply in replies),
        output_tokens=sum(reply.usage.output_tokens or 0 for reply in replies),
        seconds=round(time.perf_counter() - started, 3),
        error=f"{type(problem).__name__}: {problem}"[:500],
        cut_off=isinstance(problem, exceptions.OutputTokenLimitExceeded),
    )


def _done(name: str, started: float, usage: Any) -> extraction.ModelCall:
    return extraction.ModelCall(
        name=name,
        requests=usage.requests or 1,
        input_tokens=usage.input_tokens or 0,
        output_tokens=usage.output_tokens or 0,
        seconds=round(time.perf_counter() - started, 3),
    )


class PydanticAIExtractor:
    """Proposes the facts of one mail in one typed model call.

    Implements `extraction.ClaimExtractor`.
    """

    def __init__(self, model: Any, *, seconds: float = CALL_SECONDS) -> None:
        """Initializes the extractor.

        Args:
            model: The model for the call.
            seconds: The most time one mail may take.
        """
        self._model = model
        self._seconds = seconds

    async def extract(
        self, system: str, prompt: str, *, output_tokens: int
    ) -> extraction.Extracted:
        """Sends the mail. Returns no extraction if the call fails."""
        agent = pydantic_ai.Agent(
            self._model,
            output_type=pydantic_ai.NativeOutput(extraction.RawExtraction),
            system_prompt=system,
            model_settings=_settings(output_tokens),
            retries=2,
        )
        started = time.perf_counter()
        with pydantic_ai.capture_run_messages() as seen:
            try:
                result = await agent.run(
                    prompt,
                    usage_limits=pydantic_ai.UsageLimits(
                        request_limit=1 + agents.RETRY_HEADROOM
                    ),
                    timeout=self._seconds,
                )
            except (TimeoutError, exceptions.AgentRunError) as problem:
                return extraction.Extracted(
                    extraction=None,
                    call=_failed(extraction.EXTRACTOR, started, seen, problem),
                )
        return extraction.Extracted(
            extraction=result.output,
            call=_done(extraction.EXTRACTOR, started, result.usage),
        )


class PydanticAILinker:
    """Picks what a new fact replaces in one typed model call.

    Implements `extraction.ChangeLinker`.
    """

    def __init__(self, model: Any, *, seconds: float = CALL_SECONDS) -> None:
        """Initializes the linker.

        Args:
            model: The model for the call.
            seconds: The most time one call may take.
        """
        self._model = model
        self._seconds = seconds

    async def link(self, system: str, prompt: str) -> extraction.Linked:
        """Sends the facts. Returns no links if the call fails."""
        agent = pydantic_ai.Agent(
            self._model,
            output_type=pydantic_ai.NativeOutput(extraction.RawLinks),
            system_prompt=system,
            model_settings=_settings(extraction.LINK_OUTPUT_TOKENS),
            retries=2,
        )
        started = time.perf_counter()
        with pydantic_ai.capture_run_messages() as seen:
            try:
                result = await agent.run(
                    prompt,
                    usage_limits=pydantic_ai.UsageLimits(
                        request_limit=1 + agents.RETRY_HEADROOM
                    ),
                    timeout=self._seconds,
                )
            except (TimeoutError, exceptions.AgentRunError) as problem:
                return extraction.Linked(
                    links=None,
                    call=_failed(extraction.LINKER, started, seen, problem),
                )
        return extraction.Linked(
            links=result.output,
            call=_done(extraction.LINKER, started, result.usage),
        )
