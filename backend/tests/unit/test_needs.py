import pytest

from utility_driven_rag_agent.gathering.domain import needs


def _state(coverage: float) -> needs.NeedState:
    return needs.NeedState(
        kind=needs.NeedKind.COMMITMENTS,
        likelihood=0.8,
        miss_cost=10.0,
        coverage=coverage,
        queries=[],
    )


def test_taking_an_item_raises_coverage_as_the_doc_says():
    # docs/problem/04: c = 0.10, p = 0.9 gives 0.91.
    covered = needs.cover(_state(0.10), 0.9)

    assert covered.coverage == pytest.approx(0.91)


def test_an_item_that_shows_nothing_leaves_coverage_alone():
    assert needs.cover(_state(0.4), 0.0).coverage == pytest.approx(0.4)


def test_a_reading_names_every_need_once():
    reading = needs.fallback()

    assert [kind for kind, _ in reading.by_need()] == list(needs.NeedKind)


def test_the_fallback_reading_rates_every_need_medium_with_no_queries():
    reading = needs.fallback()

    for _, need in reading.by_need():
        assert need.likelihood is needs.Level.MEDIUM
        assert need.queries == []


def test_a_reading_with_every_need_at_none_needs_nothing():
    nothing = needs.NeedReading(likelihood=needs.Level.NONE, queries=[])
    reading = needs.Reading(
        situation="Thanks.",
        commitments=nothing,
        requests=nothing,
        state=nothing,
        tone=nothing,
        background=nothing,
    )

    assert reading.needs_nothing()
    assert not needs.fallback().needs_nothing()
