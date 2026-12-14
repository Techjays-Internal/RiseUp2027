"""Where plain search would have put a message, for the same trigger.

The page shows this next to what the agents found. Two rankings over the
mail before `as_of`: text search (BM25) and semantic search (cosine of
embeddings). A message's rank is its best rank against the trigger's text
or the goal, because the agents are given both.

"Search would miss this" means: outside the top `TOP` of both rankings.
The number was fixed before any run and is shown on the page.
"""

from collections.abc import Mapping

import pydantic

TOP = 10


def ranked(
    scores: Mapping[str, float], *, matches_only: bool = False
) -> dict[str, int]:
    """Ranks ids from 1 by falling score. Equal scores go by id.

    Args:
        scores: A score per message id.
        matches_only: Leave out ids with a score of zero or less. Right for
            BM25, where zero means no query word occurs in the message.
    """
    kept = [
        (score, message_id)
        for message_id, score in scores.items()
        if not matches_only or score > 0
    ]
    kept.sort(key=lambda pair: (-pair[0], pair[1]))
    return {message_id: place for place, (_, message_id) in enumerate(kept, 1)}


def best(*ranks: int | None) -> int | None:
    """The lowest of the ranks that exist, or None when none does."""
    found = [rank for rank in ranks if rank is not None]
    return min(found) if found else None


class SearchRank(pydantic.BaseModel, frozen=True):
    """Where the two plain searches put one message.

    `text_rank` is None when the message shares no word with the query.
    `semantic` is False when no embedding index was available, and then
    `semantic_rank` is None and nothing is claimed about semantic search.
    """

    message_id: str
    text_rank: int | None
    semantic_rank: int | None
    semantic: bool = True

    @pydantic.computed_field
    @property
    def search_would_miss(self) -> bool | None:
        """True when both searches leave it outside the top results.

        None when there is no semantic ranking to check against.
        """
        if not self.semantic or self.semantic_rank is None:
            return None
        text_misses = self.text_rank is None or self.text_rank > TOP
        return text_misses and self.semantic_rank > TOP
