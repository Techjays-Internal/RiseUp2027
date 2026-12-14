"""Checks the search-hard case file. A spike.

    cd backend
    uv run python ../spikes/retrieval/check_cases.py
    uv run python ../spikes/retrieval/check_cases.py --sheet

Two kinds of check:

1. The rules `backend/tests/unit/test_eval_cases.py` applies to the golden
   set. That test is tied to `evals/cases.jsonl`, so the same rules are
   written out here for `evals/search_hard.jsonl`.
2. The one rule that makes a case search-hard: by the trigger's own text,
   keyword search and cosine search each rank every message of every
   critical group outside the top 50. A group lists all earlier messages
   that show the same thing, a reply that quotes it included, so one easy
   message makes the whole group easy.

`--sheet` also writes `evals/search_hard_review.md`: every case with its
messages in full, for the owner to accept or reject.

Exits with status 1 if any check fails.
"""

import argparse
import asyncio
import collections
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402

from utility_driven_rag_agent.gathering.domain import grading  # noqa: E402
from utility_driven_rag_agent.gathering.domain import mail  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    case_files,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    embedding_index,
)

HARD = benches.ROOT / "evals" / "search_hard.jsonl"
SHEET = benches.ROOT / "evals" / "search_hard_review.md"
HARD_RANK = 50
# A message longer than this is cut in the review sheet.
SHEET_CHARS = 2200


def _squash(text: str) -> str:
    return " ".join(text.split())


def _cited(case: grading.Case) -> set[str]:
    grouped = {i for group in case.critical_groups for i in group}
    return grouped | {
        *case.critical_ids,
        *case.superseded_ids,
        *case.noise_ids,
    }


def shape_faults(
    cases: list[grading.Case], by_id: dict[str, mail.Message]
) -> list[str]:
    """What breaks the golden set's rules. Empty when all hold."""
    faults: list[str] = []
    counts = collections.Counter(case.case_id for case in cases)
    faults += [f"{i}: case id used twice" for i, n in counts.items() if n > 1]
    for case in cases:
        name = case.case_id
        named = {case.trigger_id, *case.quotes, *_cited(case)}
        missing = sorted(named - set(by_id))
        if missing:
            faults.append(f"{name}: no such message {missing}")
            continue
        if case.as_of != by_id[case.trigger_id].sent_at:
            faults.append(f"{name}: as_of is not the trigger's time")
        for message_id in sorted(_cited(case)):
            if by_id[message_id].sent_at >= case.as_of:
                faults.append(f"{name}: {message_id} is not earlier mail")
        if not all(case.critical_groups):
            faults.append(f"{name}: an empty critical group")
        for message_id in case.critical_ids:
            holding = [g for g in case.critical_groups if message_id in g]
            if len(holding) != 1:
                faults.append(f"{name}: {message_id} must lead one group")
        if bool(case.critical_groups) != bool(case.critical_ids):
            faults.append(f"{name}: groups and critical ids disagree")
        if case.expect_no_gathering and (_cited(case) or case.expect_gap):
            faults.append(f"{name}: expects nothing and something")
        if case.expect_gap and case.critical_groups:
            faults.append(f"{name}: expects a gap and evidence")
        unquoted = sorted((_cited(case) | {case.trigger_id}) - set(case.quotes))
        if unquoted:
            faults.append(f"{name}: no quote for {unquoted}")
        for message_id, quote in case.quotes.items():
            message = by_id[message_id]
            text = f"{message.subject} {message.body} {message.quoted}"
            if _squash(quote) not in _squash(text):
                faults.append(f"{name}: quote not in {message_id}")
    return faults


async def ranks(
    bench: benches.Bench, case: grading.Case
) -> tuple[
    dict[str, tuple[int | None, int | None]],
    list[tuple[int | None, int | None]],
]:
    """Keyword and cosine ranks for the trigger: per message, per group.

    A group lists messages that show the same thing, so its rank is the
    rank of its best-placed message.
    """
    keyword = bench.keyword(bench.trigger_text(case), case)
    vector = await bench.embed(embedding_index.text_of(bench.trigger(case)))
    cosine = bench.cosine(vector, case)
    wanted = sorted({i for group in case.critical_groups for i in group})
    each = {
        message_id: (
            benches.place(keyword, [message_id]),
            benches.place(cosine, [message_id]),
        )
        for message_id in wanted
    }
    groups = [
        (benches.place(keyword, group), benches.place(cosine, group))
        for group in case.critical_groups
    ]
    return each, groups


def _outside(rank: int | None) -> bool:
    return rank is None or rank > HARD_RANK


def _shown(rank: int | None) -> str:
    return "not found" if rank is None else str(rank)


def _block(message: mail.Message) -> str:
    body = message.body.strip()
    if len(body) > SHEET_CHARS:
        body = body[:SHEET_CHARS] + "\n[... cut here, the message goes on]"
    quoted = "    " + body.replace("\n", "\n    ")
    return (
        f"`{message.id}`, {message.sent_at[:10]}, from {message.sender}, "
        f'subject "{message.subject}"\n\n{quoted}\n'
    )


def sheet(
    cases: list[grading.Case],
    by_id: dict[str, mail.Message],
    found: dict[str, dict[str, tuple[int | None, int | None]]],
) -> str:
    """The review sheet: one section per case, messages in full."""
    parts = [
        "# Search-hard cases: review sheet\n",
        "Written by `spikes/retrieval/check_cases.py --sheet` from "
        "`evals/search_hard.jsonl`. Do not edit by hand.\n",
        "A model picked these cases. Each one claims: to handle the "
        "trigger, the earlier message must be known, and neither plain "
        "search finds it from the trigger's own words (rank above "
        f"{HARD_RANK} in both).\n",
        "For each case, read the trigger and the earlier message, then "
        "mark one box. Reject a case if the earlier message is not really "
        "needed.\n",
    ]
    for case in cases:
        parts.append(f"\n## {case.case_id}\n")
        parts.append("- [ ] accept\n- [ ] reject, because:\n")
        parts.append(f"**Why it is a case.** {case.notes}\n")
        parts.append("**The trigger**\n")
        parts.append(_block(by_id[case.trigger_id]))
        for group in case.critical_groups:
            for message_id in group:
                by_keyword, by_cosine = found[case.case_id][message_id]
                parts.append(
                    "**Earlier message that must be known** (keyword rank "
                    f"{_shown(by_keyword)}, cosine rank {_shown(by_cosine)})\n"
                )
                parts.append(_block(by_id[message_id]))
                parts.append(
                    f'The line that matters: "{case.quotes[message_id]}"\n'
                )
    return "\n".join(parts)


async def main() -> None:
    """Checks the case file and prints what fails."""
    parser = argparse.ArgumentParser(description="Check search-hard cases.")
    parser.add_argument("--cases", type=pathlib.Path, default=HARD)
    parser.add_argument("--sheet", action="store_true")
    arguments = parser.parse_args()
    bench = benches.Bench()
    by_id = {message.id: message for message in bench.mailbox.all_messages()}
    cases = case_files.load_cases(arguments.cases.resolve())
    faults = shape_faults(cases, by_id)
    found: dict[str, dict[str, tuple[int | None, int | None]]] = {}
    if not faults:
        for case in cases:
            found[case.case_id], groups = await ranks(bench, case)
            for number, (by_keyword, by_cosine) in enumerate(groups, 1):
                hard = _outside(by_keyword) and _outside(by_cosine)
                if not hard:
                    faults.append(
                        f"{case.case_id}: group {number} is in a top "
                        f"{HARD_RANK} (keyword {_shown(by_keyword)}, "
                        f"cosine {_shown(by_cosine)})"
                    )
                print(
                    f"{case.case_id:<4} group {number}  best keyword "
                    f"{_shown(by_keyword):>9}  best cosine "
                    f"{_shown(by_cosine):>5}  {'hard' if hard else 'NOT HARD'}"
                )
    print(f"\ncases   {len(cases)} from {arguments.cases.resolve()}")
    if faults:
        print("FAILED")
        for fault in faults:
            print(f"  {fault}")
        sys.exit(1)
    print("Every case keeps the golden set's rules and is search-hard.")
    if arguments.sheet:
        SHEET.write_text(sheet(cases, by_id, found), "utf-8")
        print(f"wrote   {SHEET.relative_to(benches.ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
