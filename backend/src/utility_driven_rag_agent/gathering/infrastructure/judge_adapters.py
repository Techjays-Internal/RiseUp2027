"""The local model as the judge of one claim.

One call per claim, typed output, the same fixed settings as the
writer: no sampling, a fixed seed, thinking off.
"""

from typing import Any

import pydantic_ai
from pydantic_ai import exceptions

from utility_driven_rag_agent.gathering.domain import judging

# A verdict and one sentence.
JUDGE_OUTPUT_TOKENS = 200


class PydanticAIClaimJudge:
    """Judges one claim in one model call.

    Implements `judging_service.ClaimJudge`.
    """

    def __init__(self, model: Any, *, seconds: float = 120.0) -> None:
        """Initializes the judge.

        Args:
            model: The model for the call.
            seconds: The most one call may take.
        """
        self._model = model
        self._seconds = seconds

    async def judge(self, system: str, prompt: str) -> judging.Judged | None:
        """Sends the two texts as they are. A failed call gives None."""
        agent = pydantic_ai.Agent(
            self._model,
            output_type=pydantic_ai.NativeOutput(judging.Judged),
            system_prompt=system,
            model_settings={
                "temperature": 0,
                "seed": 0,
                "max_tokens": JUDGE_OUTPUT_TOKENS,
                "thinking": False,
            },
            retries=2,
        )
        try:
            result = await agent.run(prompt, timeout=self._seconds)
        except TimeoutError, exceptions.AgentRunError:
            return None
        return result.output
