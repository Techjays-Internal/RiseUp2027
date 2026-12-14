"""Shows what a plain keyword search returns for a trigger message.

    uv run python -I scripts/keyword_rank.py --case A1
    uv run python -I scripts/keyword_rank.py --trigger m-0123456789 \
        --find m-abcdef0123

Ranks every message sent before the trigger with BM25, using the words of
the trigger's subject and new text as the query. Prints the top ten and the
rank of each message that matters. With `--case`, the trigger and the
messages that matter come from data/mailbox/answer_key.json.

This is the evidence for "similar is not the same as useful": for a
hidden-constraint case, the message that matters is not in the top ten.
"""

import argparse
import collections
import json
import math
import pathlib
import re
from typing import Any

_ROOT = pathlib.Path(__file__).resolve().parents[2]
_MAILBOX = _ROOT / "data" / "mailbox"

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


def _words(text: str) -> list[str]:
    return [
        word
        for word in _WORD.findall(text.lower())
        if word not in _STOPWORDS and len(word) > 1
    ]


def _document(message: dict[str, Any]) -> list[str]:
    parts = (message["subject"], message["body"], message["quoted"])
    return _words(" ".join(parts))


def rank(
    messages: list[dict[str, Any]], trigger: dict[str, Any]
) -> list[tuple[float, dict[str, Any]]]:
    """Ranks the messages sent before the trigger against its words.

    Args:
        messages: The whole slice.
        trigger: The message whose subject and new text form the query.

    Returns:
        Every earlier message with a score above zero, best first.
    """
    earlier = [m for m in messages if m["sent_at"] < trigger["sent_at"]]
    documents = [_document(message) for message in earlier]
    average = sum(map(len, documents)) / max(len(documents), 1)
    containing: collections.Counter[str] = collections.Counter()
    for document in documents:
        containing.update(set(document))
    query = set(_words(f"{trigger['subject']} {trigger['body']}"))

    ranked: list[tuple[float, dict[str, Any]]] = []
    for message, document in zip(earlier, documents, strict=True):
        counts = collections.Counter(document)
        score = 0.0
        for word in query:
            if word not in counts:
                continue
            rarity = math.log(
                1
                + (len(documents) - containing[word] + 0.5)
                / (containing[word] + 0.5)
            )
            length = 1 - _B + _B * len(document) / average
            score += (
                rarity
                * counts[word]
                * (_K1 + 1)
                / (counts[word] + _K1 * length)
            )
        if score > 0:
            ranked.append((score, message))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["id"]))
    return ranked


def main() -> None:
    """Prints the top ten for a trigger and the ranks of chosen messages."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", help="A case_id from the answer key.")
    parser.add_argument("--trigger", help="A message id to use as trigger.")
    parser.add_argument(
        "--find", nargs="*", default=[], help="Message ids to locate."
    )
    arguments = parser.parse_args()

    lines = (_MAILBOX / "messages.jsonl").read_text("utf-8").splitlines()
    messages: list[dict[str, Any]] = [json.loads(line) for line in lines]
    by_id = {message["id"]: message for message in messages}
    trigger_id: str = arguments.trigger
    wanted: list[str] = list(arguments.find)
    if arguments.case:
        key = json.loads((_MAILBOX / "answer_key.json").read_text("utf-8"))
        case = next(c for c in key["cases"] if c["case_id"] == arguments.case)
        trigger_id = case["trigger_id"]
        wanted = [*case["critical_ids"], *wanted]
    trigger = by_id[trigger_id]

    ranked = rank(messages, trigger)
    position = {pair[1]["id"]: i for i, pair in enumerate(ranked, start=1)}
    print(f"trigger  {trigger_id}  {trigger['sent_at']}  {trigger['subject']}")
    print(f"query    {' '.join(sorted(set(_words(trigger['body']))))[:300]}")
    print(f"ranked   {len(ranked)} earlier messages share a query word")
    for place, (score, message) in enumerate(ranked[:10], start=1):
        print(
            f"  {place:>2}  {score:6.2f}  {message['id']}  "
            f"{message['sent_at'][:10]}  {message['subject'][:44]}"
        )
    for message_id in wanted:
        place = position.get(message_id)
        where = f"rank {place}" if place else "not ranked (no shared word)"
        print(f"wanted   {message_id}  {where}")


if __name__ == "__main__":
    main()
