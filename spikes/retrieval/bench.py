"""The shared bench of the search probe. A spike, not the agent.

    cd backend
    uv run python ../spikes/retrieval/bench.py --check
    uv run python ../spikes/retrieval/bench.py --cases ../evals/cases.jsonl

A search route is a function: a case in, ranked message ids out, best
first. The bench runs a route on every case, refuses any result dated at
or after the case's `as_of`, and measures where the critical mail lands.

`--check` reproduces the rank table of `docs/plans/utility-search-probe.md`.
If a number differs, the bench is not measuring what the plan measured,
and nothing built on it can be trusted.

The mailbox, the keyword scores and the embedding index are the app's own
code, used read only. Query vectors are cached in `runs/retrieval_lab/`.
"""

import argparse
import asyncio
from collections.abc import Awaitable
from collections.abc import Callable
import hashlib
import json
import os
import pathlib
import sys
import time

from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import references
from utility_driven_rag_agent.gathering.infrastructure import case_files
from utility_driven_rag_agent.gathering.infrastructure import embedding_index
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import reference_search
from utility_driven_rag_agent.runtime import settings

ROOT = pathlib.Path(__file__).resolve().parents[2]
LAB = ROOT / "runs" / "retrieval_lab"
GOLDEN = ROOT / "evals" / "cases.jsonl"

# Reciprocal rank fusion: the usual constant from the paper that named it
# (Cormack et al., 2009). Not tuned here.
RRF_K = 60

# The keyword ranks measured on 2026-12-05, as the plan's table gives them:
# (case, label, which messages, ranks by trigger text, ranks by goal text).
# "group": every message of the first critical group, ranks sorted.
# "best": the best-placed message of that group. "critical": the group's
# named message. "superseded": the first superseded message.
EXPECTED: list[tuple[str, str, str, list[int], list[int]]] = [
    ("A1", "critical pair", "group", [25, 26], [86, 112]),
    ("A2", "critical", "critical", [219], [6]),
    ("C1", "critical", "critical", [1], [2]),
    ("C1", "superseded", "superseded", [9], [5]),
    ("C2", "critical pair", "group", [1, 129], [12, 18]),
    ("C2", "superseded", "superseded", [629], [37]),
    ("E1", "best critical", "best", [25], [4]),
    ("E2", "critical", "critical", [7], [3]),
]


class LookAhead(Exception):
    """A route returned mail the run must not see."""


class Bench:
    """The mailbox, the cases' triggers, and the two plain searches."""

    def __init__(self) -> None:
        """Loads the mailbox and, if it was built, the embedding index."""
        os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
        self.config = settings.load()
        path = ROOT / self.config.mailbox_path
        self.mailbox = jsonl_mailbox.JsonlMailbox(path)
        self.index = embedding_index.load(
            ROOT / self.config.index_dir,
            model=self.config.embed_model,
            checksum=embedding_index.checksum_of(path),
        )
        self._embedder = reference_search.build_embedder(
            self.config.embed_model, self.config.ollama_base_url
        )
        self._sent_at = {
            message.id: message.sent_at
            for message in self.mailbox.all_messages()
        }

    def trigger(self, case: grading.Case) -> mail.Message:
        """The case's trigger message."""
        found = self.mailbox.find(case.trigger_id)
        if found is None:
            raise KeyError(f"{case.case_id}: no message {case.trigger_id}")
        return found

    def trigger_text(self, case: grading.Case) -> str:
        """The trigger as a keyword query: its subject and its new text.

        The same text the app's reference ranking uses. Quoted text is
        left out: it is earlier mail, not the trigger.
        """
        message = self.trigger(case)
        return f"{message.subject} {message.body}"

    def visible(self, case: grading.Case) -> list[str]:
        """Every message a run on this case may see, oldest first."""
        return [
            message_id
            for message_id in self.mailbox.ids_before(case.as_of)
            if message_id != case.trigger_id
        ]

    def keyword(self, query: str, case: grading.Case) -> list[str]:
        """Mail before the trigger that shares a word with the query."""
        scores = self.mailbox.text_scores(query, case.as_of)
        scores.pop(case.trigger_id, None)
        return _in_order(references.ranked(scores, matches_only=True))

    async def embed(self, text: str) -> list[float]:
        """A query's vector. Kept on disk, so a rerun asks no model."""
        key = hashlib.sha256(
            f"{self.config.embed_model}\n{text}".encode()
        ).hexdigest()[:24]
        path = LAB / "query_vectors" / f"{key}.json"
        if path.is_file():
            return json.loads(path.read_text("utf-8"))
        vector = await self._embedder.embed_query(text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(vector), "utf-8")
        return vector

    def cosine(self, vector: list[float], case: grading.Case) -> list[str]:
        """All visible mail, the nearest to the vector first."""
        if self.index is None:
            raise RuntimeError(
                "No embedding index for this model and mailbox. "
                "Run `make index` first."
            )
        scores = self.index.scores(vector, self.visible(case))
        return _in_order(references.ranked(scores))

    def guard(self, case: grading.Case, ranked: list[str]) -> None:
        """Fails loudly if a route returned mail the run must not see."""
        for message_id in ranked:
            sent_at = self._sent_at.get(message_id)
            if sent_at is None:
                raise LookAhead(f"{case.case_id}: unknown id {message_id}")
            if message_id == case.trigger_id or sent_at >= case.as_of:
                raise LookAhead(
                    f"{case.case_id}: {message_id} was sent {sent_at}, "
                    f"not before {case.as_of}"
                )


Route = Callable[[Bench, grading.Case], Awaitable[list[str]]]


def _in_order(ranks: dict[str, int]) -> list[str]:
    return sorted(ranks, key=lambda message_id: ranks[message_id])


def fuse(*rankings: list[str]) -> list[str]:
    """Mixes rankings by reciprocal rank: 1 / (60 + rank), summed."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for place, message_id in enumerate(ranking, 1):
            scores[message_id] = scores.get(message_id, 0.0) + 1 / (
                RRF_K + place
            )
    return _in_order(references.ranked(scores))


async def keyword_route(bench: Bench, case: grading.Case) -> list[str]:
    """Level 0: keyword search (BM25) with the trigger's text."""
    return bench.keyword(bench.trigger_text(case), case)


async def cosine_route(bench: Bench, case: grading.Case) -> list[str]:
    """Level 0: vector search with the trigger's text."""
    text = embedding_index.text_of(bench.trigger(case))
    return bench.cosine(await bench.embed(text), case)


async def hybrid_route(bench: Bench, case: grading.Case) -> list[str]:
    """Level 0: keyword and vector search, mixed by reciprocal rank."""
    return fuse(
        await keyword_route(bench, case), await cosine_route(bench, case)
    )


BASELINES: dict[str, Route] = {
    "keyword": keyword_route,
    "cosine": cosine_route,
    "hybrid": hybrid_route,
}


def place(ranked: list[str], ids: list[str]) -> int | None:
    """The best rank, from 1, that any of `ids` has. None: not returned."""
    wanted = set(ids)
    for rank, message_id in enumerate(ranked, 1):
        if message_id in wanted:
            return rank
    return None


def groups(case: grading.Case) -> list[list[str]]:
    """What a search must reach: each critical group, each superseded mail."""
    return [*case.critical_groups, *([i] for i in case.superseded_ids)]


async def measure(
    bench: Bench, route: Route, cases: list[grading.Case]
) -> list[dict[str, object]]:
    """Runs a route on every case that names mail to find.

    Returns one row per case: the rank of each group's best message, and
    how long the route took. Query vectors already on disk make a route
    look faster than a first run is, so time a route on a cold cache.
    """
    rows: list[dict[str, object]] = []
    for case in cases:
        wanted = groups(case)
        if not wanted:
            continue
        started = time.perf_counter()
        ranked = await route(bench, case)
        seconds = time.perf_counter() - started
        bench.guard(case, ranked)
        rows.append(
            {
                "case_id": case.case_id,
                "ranks": [place(ranked, group) for group in wanted],
                "returned": len(ranked),
                "seconds": round(seconds, 4),
            }
        )
    return rows


def found_within(rows: list[dict[str, object]], top: int) -> tuple[int, int]:
    """How many groups have a message in the top `top`, and of how many."""
    ranks = [rank for row in rows for rank in row["ranks"]]  # type: ignore[union-attr]
    return sum(1 for rank in ranks if rank is not None and rank <= top), len(
        ranks
    )


def _places(ranked: list[str], case: grading.Case, which: str) -> list[int]:
    group = case.critical_groups[0]
    if which == "group":
        wanted = [[message_id] for message_id in group]
    elif which == "best":
        wanted = [group]
    elif which == "critical":
        wanted = [[case.critical_ids[0]]]
    else:
        wanted = [[case.superseded_ids[0]]]
    # Zero stands for "not returned", so a miss still compares as a number.
    return sorted(place(ranked, ids) or 0 for ids in wanted)


def check(bench: Bench) -> bool:
    """Reproduces the plan's rank table. True when every number matches."""
    cases = {case.case_id: case for case in case_files.load_cases(GOLDEN)}
    same = True
    print(f"{'case':<5}{'message':<16}{'by trigger':<14}{'by goal':<12}")
    for case_id, label, which, by_trigger, by_goal in EXPECTED:
        case = cases[case_id]
        trigger = bench.keyword(bench.trigger_text(case), case)
        goal = bench.keyword(case.goal, case)
        got_trigger = _places(trigger, case, which)
        got_goal = _places(goal, case, which)
        ok = got_trigger == by_trigger and got_goal == by_goal
        same = same and ok
        note = "" if ok else f"   EXPECTED {by_trigger} and {by_goal}"
        print(
            f"{case_id:<5}{label:<16}{got_trigger!s:<14}{got_goal!s:<12}{note}"
        )
    return same


async def _baselines(bench: Bench, path: pathlib.Path) -> None:
    cases = case_files.load_cases(path)
    print(f"cases   {len(cases)} from {path}")
    print(f"mail    {len(bench.mailbox.all_messages())} messages")
    print()
    print(f"{'route':<10}{'top 10':<10}{'top 50':<10}{'ms per case':<12}")
    for name, route in BASELINES.items():
        rows = await measure(bench, route, cases)
        in_10, total = found_within(rows, 10)
        in_50, _ = found_within(rows, 50)
        millis = 1000 * sum(row["seconds"] for row in rows) / max(len(rows), 1)  # type: ignore[misc]
        print(
            f"{name:<10}{f'{in_10}/{total}':<10}{f'{in_50}/{total}':<10}"
            f"{millis:<12.1f}"
        )
        for row in rows:
            print(f"    {row['case_id']:<4} ranks {row['ranks']}")


def main() -> None:
    """Checks the bench, or runs the three plain searches on a case file."""
    parser = argparse.ArgumentParser(
        description="The shared bench of the search probe."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Reproduce the plan's rank table and stop.",
    )
    parser.add_argument("--cases", type=pathlib.Path, default=GOLDEN)
    arguments = parser.parse_args()
    bench = Bench()
    if arguments.check:
        if not check(bench):
            print("\nThe bench does not reproduce the plan's table.")
            sys.exit(1)
        print("\nThe bench reproduces the plan's table.")
        return
    asyncio.run(_baselines(bench, arguments.cases.resolve()))


if __name__ == "__main__":
    main()
