"""Judges the claims of briefs, blind to where each claim came from.

The judge is asked through a port that takes two texts: the rubric and
one item's claim with its mail. Nothing else can reach it from here, so
the arm, the run and the case of a claim stay unknown to it.
"""

from collections.abc import Mapping, Sequence
from typing import Protocol

import pydantic

from utility_driven_rag_agent.gathering.domain import judging


class ClaimJudge(Protocol):
    """Port: the model call that judges one claim against its mail."""

    async def judge(self, system: str, prompt: str) -> judging.Judged | None:
        """Returns the verdict, or None when the call gave none."""
        ...


class Round(pydantic.BaseModel, frozen=True):
    """What one pass over some items gave."""

    verdicts: dict[str, judging.Judged]
    # Asked in this pass. The others were known already.
    asked: tuple[str, ...]
    # Asked and not answered. They have no verdict.
    failed: tuple[str, ...]


async def judge_items(
    items: Sequence[judging.Item],
    judge: ClaimJudge,
    known: Mapping[str, judging.Judged],
) -> Round:
    """Asks the judge about every item that has no verdict yet.

    Args:
        items: The items, each a claim and its mail and nothing else.
        judge: The model call.
        known: Verdicts from an earlier pass under the same rubric, by
            item id. An item's id is a fingerprint of its content, so a
            known verdict is for exactly this claim and this mail.

    Returns:
        The verdicts of all the given items that have one, and which
        were asked now.
    """
    verdicts: dict[str, judging.Judged] = {}
    asked: list[str] = []
    failed: list[str] = []
    system = judging.system()
    for one in items:
        if one.item_id in known:
            verdicts[one.item_id] = known[one.item_id]
            continue
        asked.append(one.item_id)
        answer = await judge.judge(system, judging.prompt(one))
        if answer is None:
            failed.append(one.item_id)
        else:
            verdicts[one.item_id] = answer
    return Round(verdicts=verdicts, asked=tuple(asked), failed=tuple(failed))
