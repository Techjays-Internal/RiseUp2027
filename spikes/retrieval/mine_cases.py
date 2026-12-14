"""Lists candidate pairs for the search-hard case set. A spike.

    cd backend
    uv run python ../spikes/retrieval/mine_cases.py

A candidate is a trigger and one earlier message that both plain searches
rank outside the top 50 for the trigger's text, and that a cheap link
still ties to the trigger:

- `figure`: they share a figure of five digits or more that few messages
  hold (a contract number, an amount, a volume);
- `person`: the earlier message is between the same people, in another
  thread, and has the wording of a request or a commitment.

The script only lists. Whether the earlier message must be known to
handle the trigger is read and decided afterwards, case by case, and the
owner reviews every case that is written.

The links favour the finder: a search level that uses the same link will
look better on these cases than it is. Each case's notes name its link.

Writes `runs/retrieval_lab/mining/candidates.jsonl`.
"""

import asyncio
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402

from utility_driven_rag_agent.gathering.domain import candidates  # noqa: E402
from utility_driven_rag_agent.gathering.domain import grading  # noqa: E402
from utility_driven_rag_agent.gathering.domain import mail  # noqa: E402
from utility_driven_rag_agent.gathering.domain import needs  # noqa: E402
from utility_driven_rag_agent.gathering.domain import scoring  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    embedding_index,
)

OUT = benches.LAB / "mining" / "candidates.jsonl"

# Triggers come from the last months of the mailbox, as the golden cases
# do, so that most of the mail is earlier than they are.
TRIGGERS_FROM = "2002-03-01"
# A trigger a person wrote: not empty, not a report.
TRIGGER_MIN_CHARS = 60
TRIGGER_MAX_CHARS = 2500
# Outside this rank in both searches, a message counts as missed.
HARD_RANK = 50
# A figure that more earlier messages than this hold links nothing.
FIGURE_MAX_MESSAGES = 12
# A person link only reaches this far back.
PERSON_DAYS = 150
CONFIG = scoring.ScoringConfig()


def _hit(
    message: mail.Message, owner: str, people: list[str]
) -> candidates.Hit:
    return candidates.describe(message, owner=owner, people=people, share={})


def _case(message: mail.Message) -> grading.Case:
    """A bare case around a trigger, for the bench's searches."""
    return grading.Case(
        case_id=message.id,
        behaviour="A",
        trigger_id=message.id,
        as_of=message.sent_at,
        goal="",
        critical_ids=[],
        critical_groups=[],
        superseded_ids=[],
        noise_ids=[],
        expect_gap=False,
        expect_conflict=False,
        expect_no_gathering=False,
        quotes={},
        verified_by="model",
        notes="",
    )


def _days_between(earlier: str, later: str) -> float:
    import datetime

    a = datetime.datetime.fromisoformat(earlier.replace("Z", "+00:00"))
    b = datetime.datetime.fromisoformat(later.replace("Z", "+00:00"))
    return (b - a).total_seconds() / 86400


async def main() -> None:
    """Scans every late trigger and writes the candidate pairs."""
    bench = benches.Bench()
    owner = bench.config.mailbox_owner
    messages = bench.mailbox.all_messages()
    by_figure: dict[str, list[mail.Message]] = {}
    for message in messages:
        for figure in candidates.figures_of(message):
            by_figure.setdefault(figure, []).append(message)

    triggers = [
        message
        for message in messages
        if message.sent_at >= TRIGGERS_FROM
        and TRIGGER_MIN_CHARS <= len(message.body) <= TRIGGER_MAX_CHARS
        and not scoring.is_mass(_hit(message, owner, []), CONFIG)
    ]
    print(f"triggers  {len(triggers)} since {TRIGGERS_FROM}")

    rows: list[dict[str, object]] = []
    for count, trigger in enumerate(triggers, 1):
        case = _case(trigger)
        people = candidates.people(trigger, owner)
        linked: dict[str, tuple[str, str]] = {}
        for figure in candidates.figures_of(trigger):
            holders = [
                m for m in by_figure[figure] if m.sent_at < trigger.sent_at
            ]
            if 0 < len(holders) <= FIGURE_MAX_MESSAGES:
                for message in holders:
                    if message.thread_id != trigger.thread_id:
                        linked.setdefault(message.id, ("figure", figure))
        for message in messages:
            if message.sent_at >= trigger.sent_at:
                break
            if message.id in linked or message.thread_id == trigger.thread_id:
                continue
            if _days_between(message.sent_at, trigger.sent_at) > PERSON_DAYS:
                continue
            hit = _hit(message, owner, people)
            if not hit.shares_person or scoring.is_mass(hit, CONFIG):
                continue
            cues = [
                kind.value
                for kind in (
                    needs.NeedKind.COMMITMENTS,
                    needs.NeedKind.REQUESTS,
                )
                if hit.cue.get(kind) is candidates.Cue.NEW
            ]
            if cues and len(message.body) >= 40:
                linked[message.id] = ("person", "+".join(cues))
        if not linked:
            continue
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
        for message_id, (link, detail) in linked.items():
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
                    "link": link,
                    "detail": detail,
                    "keyword_rank": by_keyword,
                    "cosine_rank": by_cosine,
                }
            )
        if count % 100 == 0:
            print(f"  {count} triggers, {len(rows)} pairs", flush=True)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(row) for row in rows) + "\n", "utf-8")
    by_link: dict[str, int] = {}
    for row in rows:
        by_link[str(row["link"])] = by_link.get(str(row["link"]), 0) + 1
    print(f"pairs     {len(rows)} {by_link}")
    print(f"triggers with a pair  {len({row['trigger_id'] for row in rows})}")
    print(f"wrote     {OUT.relative_to(benches.ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
