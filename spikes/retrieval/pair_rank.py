"""Shows messages, and where the plain searches rank one for a trigger.

    cd backend
    uv run python ../spikes/retrieval/pair_rank.py show m-80a445803f
    uv run python ../spikes/retrieval/pair_rank.py rank TRIGGER_ID ID [ID...]
    uv run python ../spikes/retrieval/pair_rank.py find TRIGGER_ID WORDS...

A helper for writing search-hard cases. `rank` uses the trigger's text
only, as the probe does, and only mail sent before the trigger. `find`
is for the case writer: it searches the earlier mail with the writer's
own words, and shows where the trigger's text ranks each result.
"""

import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402
import mine_cases  # noqa: E402

from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    embedding_index,
)


FIND_ROWS = 14
FIND_CHARS = 230


def show(bench: benches.Bench, ids: list[str]) -> None:
    """Prints each message in full."""
    for message_id in ids:
        message = bench.mailbox.find(message_id)
        if message is None:
            print(f"{message_id}: no such message\n")
            continue
        print(
            f"=== {message.id}  thread {message.thread_id}  {message.sent_at}"
        )
        print(f"From: {message.sender}")
        print(
            f"To: {', '.join(message.to[:6])}   Cc: {', '.join(message.cc[:6])}"
        )
        print(f"Subject: {message.subject}\n")
        print(message.body)
        if message.quoted:
            print(f"\n[quoted or forwarded]\n{message.quoted[:2500]}")
        print()


async def rank(bench: benches.Bench, trigger_id: str, ids: list[str]) -> None:
    """Prints the keyword and cosine rank of each id for the trigger."""
    trigger = bench.mailbox.find(trigger_id)
    if trigger is None:
        print(f"{trigger_id}: no such message")
        return
    case = mine_cases._case(trigger)  # noqa: SLF001
    keyword = bench.keyword(bench.trigger_text(case), case)
    vector = await bench.embed(embedding_index.text_of(trigger))
    cosine = bench.cosine(vector, case)
    for message_id in ids:
        message = bench.mailbox.find(message_id)
        if message is None or message.sent_at >= trigger.sent_at:
            print(f"{message_id}: not sent before the trigger")
            continue
        by_keyword = benches.place(keyword, [message_id])
        by_cosine = benches.place(cosine, [message_id])
        hard = (by_keyword is None or by_keyword > 50) and (
            by_cosine is not None and by_cosine > 50
        )
        print(
            f"{message_id}  keyword {by_keyword}  cosine {by_cosine}  "
            f"{'SEARCH-HARD' if hard else 'not search-hard'}"
        )


async def find(bench: benches.Bench, trigger_id: str, words: str) -> None:
    """Prints earlier mail that matches the words, with the trigger's ranks."""
    trigger = bench.mailbox.find(trigger_id)
    if trigger is None:
        print(f"{trigger_id}: no such message")
        return
    case = mine_cases._case(trigger)  # noqa: SLF001
    keyword = bench.keyword(bench.trigger_text(case), case)
    vector = await bench.embed(embedding_index.text_of(trigger))
    cosine = bench.cosine(vector, case)
    for message_id in bench.keyword(words, case)[:FIND_ROWS]:
        message = bench.mailbox.find(message_id)
        if message is None:
            continue
        by_keyword = benches.place(keyword, [message_id])
        by_cosine = benches.place(cosine, [message_id])
        same = "same thread" if message.thread_id == trigger.thread_id else ""
        text = " ".join(message.body.split())[:FIND_CHARS]
        print(
            f"{message.id} {message.sent_at[:10]} kw={by_keyword} "
            f"cos={by_cosine} {message.sender.split('@')[0]} | "
            f"{message.subject[:50]} {same}\n     {text}"
        )


def main() -> None:
    """Runs `show`, `rank` or `find`."""
    bench = benches.Bench()
    if sys.argv[1] == "show":
        show(bench, sys.argv[2:])
    elif sys.argv[1] == "find":
        asyncio.run(find(bench, sys.argv[2], " ".join(sys.argv[3:])))
    else:
        asyncio.run(rank(bench, sys.argv[2], sys.argv[3:]))


if __name__ == "__main__":
    main()
