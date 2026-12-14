"""Lists candidate pairs for the search-hard set by what was written next.

    cd backend
    uv run python ../spikes/retrieval/mine_replies.py

`mine_cases.py` ties a trigger to an earlier message by a shared figure or
by the same people. Most of what it lists is noise. This script uses a
stronger sign that an earlier message was needed: what the thread said
after the trigger.

For each trigger, take the messages that follow it in its own thread
within two weeks. A rare word or figure that they use, that the trigger
does not hold, and that an earlier message in another thread does hold,
ties that earlier message to the trigger: somebody had to know it to
write what came next.

No search route can see what follows a trigger, so this link favours no
search level. It only lists. Each pair is still read and decided by hand.

Writes `runs/retrieval_lab/mining/replies.jsonl`.
"""

import asyncio
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402
import mine_cases  # noqa: E402

from utility_driven_rag_agent.gathering.domain import candidates  # noqa: E402
from utility_driven_rag_agent.gathering.domain import mail  # noqa: E402
from utility_driven_rag_agent.gathering.domain import scoring  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    embedding_index,
)

OUT = benches.LAB / "mining" / "replies.jsonl"

# Triggers from the last year of the mailbox. Wider than `mine_cases`,
# because this link is rarer.
TRIGGERS_FROM = "2001-06-01"
TRIGGER_MIN_CHARS = 40
TRIGGER_MAX_CHARS = 2500
# What follows a trigger counts for this many days.
FOLLOW_DAYS = 14
# A word or figure that more messages than this hold ties nothing.
RARE_MAX_MESSAGES = 8
# The earlier message may be this old at most.
EARLIER_DAYS = 365
HARD_RANK = mine_cases.HARD_RANK
CONFIG = scoring.ScoringConfig()

_WORD = re.compile(r"[a-z][a-z0-9'#&/-]{3,}")


def _terms(message: mail.Message, *, quoted: bool) -> set[str]:
    """The words and figures of a message's own text."""
    text = f"{message.subject}\n{message.body}"
    if quoted:
        text = f"{text}\n{message.quoted}"
    words = set(_WORD.findall(text.lower()))
    return words | {f"#{figure}" for figure in candidates.figures(text)}


async def main() -> None:
    """Scans the triggers and writes the candidate pairs."""
    bench = benches.Bench()
    owner = bench.config.mailbox_owner
    messages = bench.mailbox.all_messages()
    own = {message.id: _terms(message, quoted=False) for message in messages}
    holders: dict[str, list[mail.Message]] = {}
    for message in messages:
        for term in own[message.id]:
            holders.setdefault(term, []).append(message)
    threads: dict[str, list[mail.Message]] = {}
    for message in messages:
        threads.setdefault(message.thread_id, []).append(message)

    triggers = [
        message
        for message in messages
        if message.sent_at >= TRIGGERS_FROM
        and TRIGGER_MIN_CHARS <= len(message.body) <= TRIGGER_MAX_CHARS
        and len(threads[message.thread_id]) > 1
        and not scoring.is_mass(
            candidates.describe(message, owner=owner, people=[], share={}),
            CONFIG,
        )
    ]
    print(f"triggers  {len(triggers)} since {TRIGGERS_FROM}")

    rows: list[dict[str, object]] = []
    for count, trigger in enumerate(triggers, 1):
        seen = _terms(trigger, quoted=True)
        # Everything the thread held up to the trigger is already known.
        for message in threads[trigger.thread_id]:
            if message.sent_at <= trigger.sent_at:
                seen |= _terms(message, quoted=True)
        linked: dict[str, list[str]] = {}
        via: dict[str, str] = {}
        for later in threads[trigger.thread_id]:
            if later.sent_at <= trigger.sent_at:
                continue
            if (
                mine_cases._days_between(  # noqa: SLF001
                    trigger.sent_at, later.sent_at
                )
                > FOLLOW_DAYS
            ):
                continue
            for term in sorted(own[later.id] - seen):
                earlier = [
                    message
                    for message in holders[term]
                    if message.sent_at < trigger.sent_at
                ]
                if not 0 < len(earlier) <= RARE_MAX_MESSAGES:
                    continue
                for message in earlier:
                    if message.thread_id == trigger.thread_id:
                        continue
                    if (
                        mine_cases._days_between(  # noqa: SLF001
                            message.sent_at, trigger.sent_at
                        )
                        > EARLIER_DAYS
                    ):
                        continue
                    if term not in linked.setdefault(message.id, []):
                        linked[message.id].append(term)
                    via.setdefault(message.id, later.id)
        if not linked:
            continue
        case = mine_cases._case(trigger)  # noqa: SLF001
        keyword = {
            message_id: rank
            for rank, message_id in enumerate(
                bench.keyword(bench.trigger_text(case), case), 1
            )
        }
        vector = await bench.embed(embedding_index.text_of(trigger))
        cosine = {
            message_id: rank
            for rank, message_id in enumerate(bench.cosine(vector, case), 1)
        }
        for message_id, terms in linked.items():
            by_keyword = keyword.get(message_id)
            by_cosine = cosine[message_id]
            if by_keyword is not None and by_keyword <= HARD_RANK:
                continue
            if by_cosine <= HARD_RANK:
                continue
            rows.append(
                {
                    "trigger_id": trigger.id,
                    "message_id": message_id,
                    "link": "reply",
                    "terms": terms,
                    "via": via[message_id],
                    "keyword_rank": by_keyword,
                    "cosine_rank": by_cosine,
                }
            )
        if count % 200 == 0:
            print(f"  {count} triggers, {len(rows)} pairs", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(row) for row in rows) + "\n", "utf-8")
    print(f"pairs     {len(rows)}")
    print(f"triggers with a pair  {len({row['trigger_id'] for row in rows})}")
    print(f"wrote     {OUT.relative_to(benches.ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
