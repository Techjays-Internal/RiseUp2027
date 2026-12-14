"""One typed model call, for the controller and for the writer.

Both send one input as it is and read an answer of a fixed form. When
the answer does not fit the form the model is asked again. Every such
attempt is a request the run has to pay for, so the caller says how
many attempts the call may make (`budgets.Ledger.attempts`) and this
module holds the call to it. The one rule stands here once, so the
controller's calls and the writer's cannot count attempts differently.
"""

import json
import time
from typing import Any

import pydantic
import pydantic_ai
from pydantic_ai import exceptions
from pydantic_ai import messages as ai_messages

from utility_driven_rag_agent.gathering.domain import traces


class Called(pydantic.BaseModel, frozen=True):
    """One typed call: its answer, or why there is none."""

    # None when no attempt gave an answer of the form.
    output: Any
    step: traces.TraceStep
    # The attempts made, each one a request to the model.
    requests: int
    detail: str = ""


async def call(
    model: Any,
    output_type: type[pydantic.BaseModel],
    *,
    name: str,
    system: str,
    prompt: str,
    max_tokens: int,
    seconds: float,
    attempts: int,
) -> Called:
    """Sends one input as it is and reads a typed answer.

    Args:
        model: The model for the call.
        output_type: The form of the answer.
        name: The step's name in the trace.
        system: The system text, as composed.
        prompt: The prompt, as composed.
        max_tokens: The most the model may answer, per attempt.
        seconds: The most the call may take, all attempts together.
        attempts: The most attempts: the first one and the retries
            after an answer that does not fit the form. At least 1.

    Returns:
        The answer with the attempts made. A failed call gives no
        answer and says why. Never more requests than `attempts`.
    """
    allowed = max(1, attempts)
    agent = pydantic_ai.Agent(
        model,
        output_type=pydantic_ai.NativeOutput(output_type),
        system_prompt=system,
        # Fixed seed, no sampling, thinking off: the same for every
        # call of the shared pipeline.
        model_settings={
            "temperature": 0,
            "seed": 0,
            "max_tokens": max_tokens,
            "thinking": False,
        },
        retries=allowed - 1,
    )
    arguments = {"attempts_allowed": allowed}
    started = time.perf_counter()
    with pydantic_ai.capture_run_messages() as exchanged:
        try:
            result = await agent.run(
                prompt,
                usage_limits=pydantic_ai.UsageLimits(request_limit=allowed),
                timeout=seconds,
            )
        except (TimeoutError, exceptions.AgentRunError) as problem:
            replies = [
                one
                for one in exchanged
                if isinstance(one, ai_messages.ModelResponse)
            ]
            detail = f"{type(problem).__name__}: {problem}"
            # An attempt that timed out was sent and has no reply, so
            # the requests are counted, not the replies. The library
            # writes a request down before it checks the limit: one
            # past the limit was written and never sent.
            sent = sum(
                1
                for one in exchanged
                if isinstance(one, ai_messages.ModelRequest)
            )
            made = max(1, len(replies), min(sent, allowed))
            return Called(
                output=None,
                step=traces.TraceStep(
                    kind=traces.StepKind.MODEL,
                    name=name,
                    latency_seconds=round(time.perf_counter() - started, 3),
                    input_tokens=sum(
                        one.usage.input_tokens or 0 for one in replies
                    ),
                    output_tokens=sum(
                        one.usage.output_tokens or 0 for one in replies
                    ),
                    arguments={**arguments, "attempts": made},
                    result={"error": detail},
                    note="the model call failed",
                ),
                requests=made,
                detail=detail,
            )
    usage = result.usage
    made = max(1, usage.requests)
    return Called(
        output=result.output,
        step=traces.TraceStep(
            kind=traces.StepKind.MODEL,
            name=name,
            latency_seconds=round(time.perf_counter() - started, 3),
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
            arguments={**arguments, "attempts": made},
            result={
                "text": json.dumps(result.output.model_dump(mode="json")),
                "tool_calls": [],
            },
        ),
        requests=made,
    )
