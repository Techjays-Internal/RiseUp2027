"""Utility search: rank the whole mailbox by usefulness. A spike.

    cd backend
    uv run --with numpy python ../spikes/retrieval/utility_search.py
    uv run --with numpy python ../spikes/retrieval/utility_search.py \\
        --cases ../evals/search_hard.jsonl

For one trigger, every earlier message gets a score by arithmetic:

    evidence(m, need) = 0.5 x profile(m, need) x trust(m) x matter(m)
    value(m)          = sum over needs of
                          matters(need) x miss cost(need)
                          x (1 - covered(need)) x evidence(m, need)
    score(m)          = value(m) - 0.7 x reading cost(m)

The best message is picked, the needs it serves count as more covered,
and the rest are scored again, for as long as the best one is worth more
than it costs to read. Every message after that follows in the order of
its score with nothing covered. That is the formula of `docs/problem/04`
and of the app's `scoring.py`, with the same numbers.

Why the picking stops: five needs are soon covered. A first version kept
picking to 50 and ordered the rest by their score at that point. With
every need covered that score is only "minus the reading cost", so the
list was sorted by length. Seen on the golden cases, before any run on
the search-hard set. What differs is
where each input comes from, so that no keyword search has to fetch a
pool first:

| Input | Level 1: arithmetic only |
|---|---|
| profile(m, need) | Stored once per message: how near its vector is to a fixed description of that kind of fact |
| trust(m) | Stored once: 0.2 for mass mail |
| matters(need) | The trigger's vector against a fixed description of the need |
| matter(m) | Is it about the same thing: the trigger's vector against the message's, or a shared figure |

Numpy is used for the arithmetic, through `uv run --with numpy`. The
backend does not depend on it.

Not built at this level: the "replaced by a later mail" and age flags.
"""

import argparse
import asyncio
import bisect
import dataclasses
import json
import pathlib
import sys
import time

import numpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import bench as benches  # noqa: E402

from utility_driven_rag_agent.gathering.domain import candidates  # noqa: E402
from utility_driven_rag_agent.gathering.domain import grading  # noqa: E402
from utility_driven_rag_agent.gathering.domain import needs  # noqa: E402
from utility_driven_rag_agent.gathering.domain import scoring  # noqa: E402
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    case_files,
)
from utility_driven_rag_agent.gathering.infrastructure import (  # noqa: E402
    embedding_index,
)

KINDS = list(needs.NeedKind)
CONFIG = scoring.ScoringConfig()

# What handling a trigger may depend on. The app's own words for each
# need (`gathering/domain/needs.py`), so nothing new is claimed here.
NEED_TEXT = {
    needs.NeedKind.COMMITMENTS: (
        "Earlier promises or agreements, by the mailbox owner or to them, "
        "that handling the trigger must not break."
    ),
    needs.NeedKind.REQUESTS: (
        "Earlier open requests or deadlines the trigger touches."
    ),
    needs.NeedKind.STATE: (
        "Earlier figures, dates, terms or decisions about the same deal, "
        "contract or account, which the trigger may repeat, change or "
        "contradict."
    ),
    needs.NeedKind.TONE: (
        "The history with this person, where it changes a reply."
    ),
    needs.NeedKind.BACKGROUND: (
        "General background, useful only if nothing else is known."
    ),
}

# What a message that serves a need looks like. Written by hand for this
# probe, after the claim kinds of `docs/problem/03`. Guesses.
PROFILE_TEXT = {
    needs.NeedKind.COMMITMENTS: (
        "A promise or an agreement: someone says they will do something, "
        "or confirms what was agreed."
    ),
    needs.NeedKind.REQUESTS: (
        "A request with a deadline: someone asks for something to be "
        "done, and by when."
    ),
    needs.NeedKind.STATE: (
        "A decision or a fact about a deal, contract or account: a "
        "figure, a date, a term, or a change to one of them."
    ),
}


@dataclasses.dataclass(frozen=True)
class Numbers:
    """The probe's own numbers. Guesses, frozen before the first full run.

    Everything else is the app's `ScoringConfig`, unchanged.
    """

    # The most messages picked one at a time, with coverage updated.
    # Picking also ends when the best one left is not worth its cost.
    # The rest follow in the order of their score with nothing covered.
    greedy: int = 50
    # Use a shared figure as a sign of "the same matter".
    figure_link: bool = True


@dataclasses.dataclass
class Store:
    """What is known about every message before any trigger arrives."""

    ids: list[str]
    sent_at: list[str]
    vectors: numpy.ndarray  # one unit vector per message
    profile: numpy.ndarray  # per message and need, 0 to 1
    trust: numpy.ndarray
    cost: numpy.ndarray
    people: list[frozenset[str]]
    by_figure: dict[str, list[int]]
    figures: list[list[str]]
    # Per need, the mailbox's vectors against the need's description,
    # sorted: the yardstick a trigger is placed on.
    need_scale: numpy.ndarray
    need_vectors: numpy.ndarray


def _unit(vector: list[float]) -> numpy.ndarray:
    found = numpy.asarray(vector, dtype=numpy.float32)
    length = float(numpy.linalg.norm(found))
    return found / length if length else found


def _percentile(values: numpy.ndarray) -> numpy.ndarray:
    """Each value as its place among all of them, from 0 to 1."""
    order = values.argsort()
    places = numpy.empty(len(values), dtype=numpy.float32)
    places[order] = numpy.linspace(0.0, 1.0, len(values), dtype=numpy.float32)
    return places


async def build_store(bench: benches.Bench) -> Store:
    """Computes the stored inputs. No model call beyond three embeddings
    of fixed texts, which are cached like any query vector."""
    if bench.index is None:
        raise RuntimeError("No embedding index. Run `make index` first.")
    config = bench.config
    stem = embedding_index._stem(config.embed_model)  # noqa: SLF001
    folder = benches.ROOT / config.index_dir
    about = json.loads((folder / f"{stem}.json").read_text("utf-8"))
    ids: list[str] = about["ids"]
    vectors = numpy.fromfile(
        folder / f"{stem}.f32", dtype=numpy.float32
    ).reshape(len(ids), about["dimensions"])

    messages = bench.mailbox.all_messages()
    if [m.id for m in messages] != ids:
        raise RuntimeError("The index and the mailbox are not in step.")
    owner = config.mailbox_owner
    hits = [
        candidates.describe(m, owner=owner, people=[], share={})
        for m in messages
    ]
    profile = numpy.ones((len(ids), len(KINDS)), dtype=numpy.float32)
    for column, kind in enumerate(KINDS):
        if kind in PROFILE_TEXT:
            described = _unit(await bench.embed(PROFILE_TEXT[kind]))
            profile[:, column] = _percentile(vectors @ described)
    need_vectors = numpy.stack(
        [_unit(await bench.embed(NEED_TEXT[kind])) for kind in KINDS]
    )
    need_scale = numpy.sort(vectors @ need_vectors.T, axis=0)
    by_figure: dict[str, list[int]] = {}
    for position, hit in enumerate(hits):
        for figure in hit.figures:
            by_figure.setdefault(figure, []).append(position)
    return Store(
        ids=ids,
        sent_at=[m.sent_at for m in messages],
        vectors=vectors,
        profile=profile,
        trust=numpy.asarray(
            [
                CONFIG.trust_mass if scoring.is_mass(hit, CONFIG) else 1.0
                for hit in hits
            ],
            dtype=numpy.float32,
        ),
        cost=numpy.asarray(
            [scoring.item_cost(hit, CONFIG) for hit in hits],
            dtype=numpy.float32,
        ),
        people=[
            frozenset({m.sender, *m.to, *m.cc}) - {owner} for m in messages
        ],
        by_figure=by_figure,
        figures=[hit.figures for hit in hits],
        need_scale=need_scale,
        need_vectors=need_vectors,
    )


@dataclasses.dataclass
class Query:
    """What is read from one trigger."""

    # Per need, how likely it matters, 0 to 1.
    matters: numpy.ndarray
    # The vector that "the same matter" is measured against.
    need_vector: numpy.ndarray


def matters_by_arithmetic(store: Store, position: int) -> numpy.ndarray:
    """How likely each need matters, with no model call.

    The trigger's stored vector against each need's description, placed
    among every message's: 0.8 means nearer to that description than 80%
    of the mailbox.
    """
    scores = store.need_vectors @ store.vectors[position]
    places = [
        numpy.searchsorted(store.need_scale[:, column], scores[column])
        / len(store.ids)
        for column in range(len(KINDS))
    ]
    return numpy.asarray(places, dtype=numpy.float32)


def _placed(
    store: Store,
    case: grading.Case,
    query: Query,
    numbers: Numbers,
) -> tuple[list[int], list[float], int, numpy.ndarray]:
    """Places every message sent before the trigger. Arithmetic only.

    Returns:
        The positions, best first. The score each had when it was placed.
        How many of them were picked one at a time, each worth more than
        its reading cost. Per message, how much it is about the trigger's
        matter, 0 to 1.
    """
    visible = bisect.bisect_left(store.sent_at, case.as_of)
    trigger = store.ids.index(case.trigger_id)
    matter = numpy.clip(store.vectors[:visible] @ query.need_vector, 0.0, 1.0)
    if numbers.figure_link:
        for figure in store.figures[trigger]:
            holders = [p for p in store.by_figure[figure] if p < visible]
            if 0 < len(holders) <= CONFIG.figure_max_messages:
                matter[holders] = numpy.maximum(
                    matter[holders], CONFIG.link_figure
                )
    profile = store.profile[:visible].copy()
    # Tone is about the person: the app's two numbers for it.
    shares = numpy.asarray(
        [
            bool(people & store.people[trigger])
            for people in store.people[:visible]
        ]
    )
    profile[:, KINDS.index(needs.NeedKind.TONE)] = numpy.where(
        shares, CONFIG.fit_tone_shared, CONFIG.fit_tone_not_shared
    )
    evidence = (
        CONFIG.p_raw * profile * store.trust[:visible, None] * matter[:, None]
    )
    weight = query.matters * numpy.asarray(
        [CONFIG.miss_cost[kind] for kind in KINDS], dtype=numpy.float32
    )
    cost = CONFIG.cost_weight * store.cost[:visible]
    covered = numpy.zeros(len(KINDS), dtype=numpy.float32)
    left = numpy.ones(visible, dtype=bool)
    if trigger < visible:
        left[trigger] = False
    order: list[int] = []
    scores: list[float] = []
    for _ in range(min(numbers.greedy, int(left.sum()))):
        score = evidence @ (weight * (1 - covered)) - cost
        score[~left] = -numpy.inf
        best = int(score.argmax())
        if score[best] <= 0:
            break
        order.append(best)
        scores.append(float(score[best]))
        left[best] = False
        covered = 1 - (1 - covered) * (1 - evidence[best])
    picked = len(order)
    score = evidence @ weight - cost
    rest = [int(p) for p in numpy.argsort(-score, kind="stable") if left[p]]
    order += rest
    scores += [float(score[p]) for p in rest]
    return order, scores, picked, matter


def rank(
    store: Store,
    case: grading.Case,
    query: Query,
    numbers: Numbers,
) -> tuple[list[str], list[float]]:
    """Ranks every message sent before the trigger. Arithmetic only.

    Returns:
        The ids, best first, and the score each had when it was placed.
    """
    order, scores, _, _ = _placed(store, case, query, numbers)
    return [store.ids[p] for p in order], scores


async def _query(
    store: Store, bench: benches.Bench, case: grading.Case
) -> Query:
    text = embedding_index.text_of(bench.trigger(case))
    return Query(
        matters=matters_by_arithmetic(store, store.ids.index(case.trigger_id)),
        need_vector=_unit(await bench.embed(text)),
    )


def level_1(store: Store, numbers: Numbers) -> benches.Route:
    """Level 1: arithmetic only. The trigger's own vector is the query."""

    async def route(bench: benches.Bench, case: grading.Case) -> list[str]:
        query = await _query(store, bench, case)
        return rank(store, case, query, numbers)[0]

    return route


async def worth_reading(
    store: Store,
    numbers: Numbers,
    bench: benches.Bench,
    case: grading.Case,
) -> list[tuple[str, float]]:
    """Level 1's picks only: the messages it rates above their reading cost.

    Returns:
        Best first, each id with how much the message is about the
        trigger's matter (0 to 1). That figure is the link a later
        estimate of the message needs: without it the app's formula sees
        no tie between the message and the trigger.
    """
    query = await _query(store, bench, case)
    order, _, picked, matter = _placed(store, case, query, numbers)
    return [(store.ids[p], float(matter[p])) for p in order[:picked]]


def new_finds(
    rows: list[dict[str, object]],
    plain: list[list[dict[str, object]]],
    top: int,
) -> list[str]:
    """Cases where this route reaches, in its top `top`, a group that no
    plain search has in its own."""
    found: list[str] = []
    for index, row in enumerate(rows):
        for group, rank_here in enumerate(row["ranks"]):  # type: ignore[arg-type]
            if rank_here is None or rank_here > top:
                continue
            others = [other[index]["ranks"][group] for other in plain]  # type: ignore[index]
            if all(rank is None or rank > top for rank in others):
                found.append(str(row["case_id"]))
                break
    return found


async def report(
    bench: benches.Bench,
    routes: dict[str, benches.Route],
    cases: list[grading.Case],
) -> dict[str, list[dict[str, object]]]:
    """Runs every route on the cases and prints one table."""
    # Warm the query-vector cache, so no route is charged for the model.
    for case in cases:
        await bench.embed(embedding_index.text_of(bench.trigger(case)))
    measured: dict[str, list[dict[str, object]]] = {}
    for name, route in routes.items():
        measured[name] = await benches.measure(bench, route, cases)
    plain = [measured["keyword"], measured["cosine"]]
    print(
        f"{'route':<22}{'top 10':<9}{'top 50':<9}{'ms':<8}"
        "new finds in top 50 (neither keyword nor cosine has it)"
    )
    for name, rows in measured.items():
        in_10, total = benches.found_within(rows, 10)
        in_50, _ = benches.found_within(rows, 50)
        millis = 1000 * sum(row["seconds"] for row in rows) / max(len(rows), 1)  # type: ignore[misc]
        finds = new_finds(rows, plain, 50)
        print(
            f"{name:<22}{f'{in_10}/{total}':<9}{f'{in_50}/{total}':<9}"
            f"{millis:<8.0f}{len(finds)} {' '.join(finds)}"
        )
    print()
    names = list(measured)
    print(f"{'case':<6}" + "".join(f"{name:<22}" for name in names))
    for index, row in enumerate(measured[names[0]]):
        print(
            f"{row['case_id']!s:<6}"
            + "".join(
                f"{measured[name][index]['ranks']!s:<22}" for name in names
            )
        )
    return measured


async def main() -> None:
    """Runs levels 0 and 1 on a case file."""
    parser = argparse.ArgumentParser(description="Utility search, level 1.")
    parser.add_argument("--cases", type=pathlib.Path, default=benches.GOLDEN)
    arguments = parser.parse_args()
    bench = benches.Bench()
    started = time.perf_counter()
    store = await build_store(bench)
    print(f"store   built in {time.perf_counter() - started:.1f} s")
    cases = case_files.load_cases(arguments.cases.resolve())
    print(f"cases   {len(cases)} from {arguments.cases.resolve()}\n")
    routes: dict[str, benches.Route] = {
        **benches.BASELINES,
        "level 1": level_1(store, Numbers()),
        "level 1, no figures": level_1(store, Numbers(figure_link=False)),
        "level 1, no coverage": level_1(store, Numbers(greedy=0)),
    }
    await report(bench, routes, cases)


if __name__ == "__main__":
    asyncio.run(main())
