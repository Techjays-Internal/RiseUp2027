"""The shared pipeline's model call: the evidence writer.

The wording is the two older agents' wording: the same system text, the
same layout of the trigger and the returned mail, the same instruction.
So a brief from an arm and a brief from an older agent were asked for
in the same way, and differ only in what evidence they were given.
"""

from collections.abc import Sequence
from typing import Any

from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import packing
from utility_driven_rag_agent.gathering.infrastructure import agents
from utility_driven_rag_agent.gathering.infrastructure import typed_calls
from utility_driven_rag_agent.gathering.infrastructure import utility_adapters

# The most of a trigger's own text the writer reads. A longer trigger is
# cut and marked, so the evidence and the answer still fit the model.
TRIGGER_CHARS = 6000
_CUT = "\n[the rest of this message is cut]"


def _as_data(
    request: gathering_service.RunRequest,
) -> gathering_service.RunRequest:
    """The request with the trigger's text marked where it imitates us.

    The trigger is mail like any other: a line of it that starts like a
    message header or like the lookup's heading must not pass for one.
    """
    message = request.trigger_message
    if message is None:
        return request.model_copy(
            update={"trigger": packing.as_content(request.trigger)}
        )
    safe = message.model_copy(
        update={
            "sender": packing.one_line(message.sender),
            "to": tuple(packing.one_line(one) for one in message.to),
            "cc": tuple(packing.one_line(one) for one in message.cc),
            "subject": packing.one_line(message.subject),
            "body": packing.as_content(message.body),
            "quoted": packing.as_content(message.quoted),
        }
    )
    return request.model_copy(update={"trigger_message": safe})


def trigger_shown(request: gathering_service.RunRequest) -> str:
    """The trigger as every model call of the shared pipeline reads it.

    Marked where its text imitates a header line, and cut when it is
    longer than `TRIGGER_CHARS`.
    """
    request = _as_data(request)
    message = request.trigger_message
    if message is not None and len(message.body) > TRIGGER_CHARS:
        shorter = message.model_copy(
            update={"body": message.body[:TRIGGER_CHARS] + _CUT}
        )
        request = request.model_copy(update={"trigger_message": shorter})
    elif message is None and len(request.trigger) > TRIGGER_CHARS:
        request = request.model_copy(
            update={"trigger": request.trigger[:TRIGGER_CHARS] + _CUT}
        )
    return agents.trigger_text(request)


# A change under test: said to the writer when it is shown no mail and
# no memory. Without it the local model cites the trigger as evidence.
NOTHING_SHOWN_NOTE = (
    "Nothing was returned, so the brief has no evidence items. The "
    "trigger is not evidence: do not cite it."
)


class PydanticAIEvidenceWriter:
    """Writes the brief in one model call with typed output.

    Implements `pipeline.EvidenceWriter`.
    """

    def __init__(
        self, model: Any, *, owner: str, note_when_nothing_shown: bool = False
    ) -> None:
        """Initializes the writer.

        Args:
            model: The model for the call.
            owner: The mailbox owner's address, for the prompt.
            note_when_nothing_shown: A change under test. Shown no mail
                and no memory, the writer is told that the trigger is
                not evidence. Off for the arms as they are compared.
        """
        self._model = model
        self._owner = owner
        self._note = note_when_nothing_shown

    def compose(
        self,
        request: gathering_service.RunRequest,
        blocks: Sequence[str],
        memory: str = "",
    ) -> tuple[str, str]:
        """Returns the system text and the prompt for these blocks.

        The memory slice, when there is one, stands between the trigger
        and the returned mail. Without it the prompt is arm A's, to the
        character.
        """
        parts = [trigger_shown(request), ""]
        if memory:
            parts += [memory, ""]
        if blocks:
            parts.append("RETURNED BY THE LOOKUP TOOL, oldest first:")
            for block in blocks:
                parts += ["", block]
        else:
            parts.append("RETURNED BY THE LOOKUP TOOL: nothing.")
            if self._note and not memory:
                parts.append(NOTHING_SHOWN_NOTE)
        parts += ["", agents.write_instruction(briefs.StopReason.FINISHED)]
        system = utility_adapters.WRITE_SYSTEM.format(owner=self._owner)
        return system, "\n".join(parts)

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> pipeline.Written:
        """Sends the input as it is. A failed call gives no brief."""
        called = await typed_calls.call(
            self._model,
            briefs.Brief,
            name=pipeline.WRITER,
            system=system,
            prompt=prompt,
            max_tokens=agents.WRITE_OUTPUT_TOKENS,
            seconds=seconds,
            attempts=attempts,
        )
        return pipeline.Written(
            brief=called.output,
            step=called.step,
            requests=called.requests,
            detail=called.detail,
        )
