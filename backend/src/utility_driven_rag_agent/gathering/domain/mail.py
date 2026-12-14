"""Mail as the agent sees it, and the keyword ranking over it.

The ranking is the BM25 from `backend/scripts/keyword_rank.py`, which proved
answer-key case A in Step 1. It is plain arithmetic, so it lives here.
"""

from collections.abc import Mapping, Sequence, Set
import math
import re

import pydantic

# The usual BM25 settings.
_K1 = 1.5
_B = 0.75

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = frozenset(
    "a about all also am an and any are as at be been but by can cc could "
    "did do does for from had has have he her him his how i if in into is "
    "it its just me my no not of on or our out re she so some than that the "
    "their them then there these they this to up us was we were what when "
    "which who will with would you your fw fwd subject".split()
)


class Message(pydantic.BaseModel, frozen=True):
    """One message of the mailbox.

    `body` is the new text of the message. `quoted` is what it quotes or
    forwards. `sent_at` is UTC in ISO 8601, so plain string comparison
    orders times correctly.
    """

    id: str
    thread_id: str
    sent_at: str
    sender: str
    to: tuple[str, ...]
    cc: tuple[str, ...]
    subject: str
    body: str
    quoted: str


def words(text: str) -> list[str]:
    """Splits text into the lower-case words the ranking counts."""
    return [
        word
        for word in _WORD.findall(text.lower())
        if word not in _STOPWORDS and len(word) > 1
    ]


def scores(
    documents: Sequence[Mapping[str, int]],
    lengths: Sequence[int],
    query: Set[str],
) -> list[float]:
    """Scores every document against the query words with BM25.

    Args:
        documents: For each document, how often each word occurs in it.
        lengths: The number of words in each document.
        query: The words to look for.

    Returns:
        One score per document, in the same order. Zero means no query
        word occurs in it.
    """
    total = len(documents)
    average = (sum(lengths) / total if total else 0.0) or 1.0
    containing = {
        word: sum(1 for document in documents if word in document)
        for word in query
    }
    rarity = {
        word: math.log(1 + (total - found + 0.5) / (found + 0.5))
        for word, found in containing.items()
    }
    result: list[float] = []
    for document, size in zip(documents, lengths, strict=True):
        length = 1 - _B + _B * size / average
        score = 0.0
        for word in query:
            count = document.get(word, 0)
            if count:
                score += (
                    rarity[word] * count * (_K1 + 1) / (count + _K1 * length)
                )
        result.append(score)
    return result


def rarity(total: int, containing: int) -> float:
    """How rare a word is: the weight BM25 gives it in `scores`.

    Args:
        total: How many documents there are.
        containing: How many of them hold the word.
    """
    return math.log(1 + (total - containing + 0.5) / (containing + 0.5))


def share(
    document: Mapping[str, int],
    query: Set[str],
    rarities: Mapping[str, float],
) -> float:
    """How much of a query a document matches, from 0 to 1.

    Each query word counts by its rarity, and only whether it occurs
    matters, not how often. Unlike a BM25 score this can be compared
    across queries: 1.0 means every query word is in the document.

    Args:
        document: How often each word occurs in the document.
        query: The words to look for.
        rarities: The rarity of each query word.
    """
    total = sum(rarities[word] for word in query)
    if not total:
        return 0.0
    matched = sum(rarities[word] for word in query if word in document)
    return matched / total
