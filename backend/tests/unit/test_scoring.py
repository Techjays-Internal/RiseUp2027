import pytest

from utility_driven_rag_agent.gathering.domain import candidates
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring

CONFIG = scoring.ScoringConfig()
COMMITMENTS = needs.NeedKind.COMMITMENTS
STATE = needs.NeedKind.STATE


def _need(
    kind: needs.NeedKind, likelihood: float, coverage: float = 0.0
) -> needs.NeedState:
    return needs.NeedState(
        kind=kind,
        likelihood=likelihood,
        miss_cost=CONFIG.miss_cost[kind],
        coverage=coverage,
        queries=[],
    )


def _hit(
    message_id: str = "m-a",
    *,
    share: dict[needs.NeedKind, float] | None = None,
    cue: candidates.Cue = candidates.Cue.NEW,
    owner_involved: bool = True,
    recipients: int = 1,
    view: str = "x" * candidates.VIEW_CHARS,
    sent_at: str = "2002-01-01T00:00:00Z",
) -> candidates.Hit:
    return candidates.Hit(
        id=message_id,
        thread_id="t-1",
        sent_at=sent_at,
        sender="a@example.com",
        subject="s",
        view=view,
        share=share or {},
        cue={
            kind: cue for kind in (COMMITMENTS, needs.NeedKind.REQUESTS, STATE)
        },
        shares_person=True,
        owner_involved=owner_involved,
        recipients=recipients,
        new_chars=100,
        figures=[],
    )


def _candidate(
    hit: candidates.Hit, floor: dict[needs.NeedKind, float] | None = None
) -> scoring.Candidate:
    return scoring.Candidate(hit=hit, floor=floor or {}, routes=["trigger"])


def test_the_worked_example_of_the_doc_holds():
    # docs/problem/04: q 0.8, L 10, c 0.10, p 0.9, a lookup costs 0.7.
    before = _need(COMMITMENTS, 0.8, coverage=0.10)

    first = scoring.value([before], {COMMITMENTS: 0.9})
    after = needs.cover(before, 0.9)
    copy = scoring.value([after], {COMMITMENTS: 0.9})

    assert first == pytest.approx(6.48)
    assert first - 0.7 == pytest.approx(5.78)
    assert after.coverage == pytest.approx(0.91)
    assert copy == pytest.approx(0.648)
    assert copy - 0.7 == pytest.approx(-0.052)


def test_nothing_can_be_worth_its_cost_when_every_need_is_none():
    states = scoring.start(
        needs.fallback().model_copy(
            update={
                kind.value: needs.NeedReading(
                    likelihood=needs.Level.NONE, queries=[]
                )
                for kind in needs.NeedKind
            }
        ),
        {},
        CONFIG,
    )

    assert scoring.ceiling(states, CONFIG) < 0


def test_low_tone_and_background_alone_are_not_worth_a_lookup():
    states = [
        _need(needs.NeedKind.TONE, 0.2),
        _need(needs.NeedKind.BACKGROUND, 0.2),
    ]

    assert scoring.ceiling(states, CONFIG) == pytest.approx(0.4 - 0.7)


def test_a_low_chance_of_a_commitment_is_worth_a_lookup():
    assert scoring.ceiling([_need(COMMITMENTS, 0.2)], CONFIG) > 0


def test_a_full_match_with_a_cue_scores_p_raw_times_the_need():
    row = scoring.score(
        _candidate(_hit(share={COMMITMENTS: 1.0})),
        [_need(COMMITMENTS, 0.8)],
        0.0,
        CONFIG,
    )

    assert row.evidence[COMMITMENTS] == pytest.approx(0.5)
    assert row.value == pytest.approx(0.8 * 10 * 0.5)
    assert row.cost == pytest.approx(1.0)
    assert row.score == pytest.approx(4.0 - 0.7)
    assert row.need is COMMITMENTS


def test_a_share_at_the_floor_or_below_matches_nothing():
    row = scoring.score(
        _candidate(_hit(share={COMMITMENTS: 0.5})),
        [_need(COMMITMENTS, 0.8)],
        0.0,
        CONFIG,
    )

    assert row.match[COMMITMENTS] == 0.0
    assert row.value == 0.0
    assert row.need is None
    assert row.score < 0


def test_a_link_counts_as_a_match_when_the_words_do_not():
    row = scoring.score(
        _candidate(_hit(), floor={STATE: CONFIG.link_figure}),
        [_need(STATE, 0.5)],
        0.0,
        CONFIG,
    )

    assert row.match[STATE] == pytest.approx(0.8)
    assert row.value == pytest.approx(0.5 * 6 * 0.5 * 0.8)


def test_a_cue_only_in_quoted_text_or_missing_lowers_the_fit():
    states = [_need(COMMITMENTS, 0.8)]

    def worth(cue: candidates.Cue) -> float:
        hit = _hit(share={COMMITMENTS: 1.0}, cue=cue)
        return scoring.score(_candidate(hit), states, 0.0, CONFIG).value

    assert worth(candidates.Cue.QUOTED) == pytest.approx(4.0 * 0.7)
    assert worth(candidates.Cue.NONE) == pytest.approx(4.0 * 0.4)


def test_mass_mail_is_trusted_a_fifth_as_much():
    states = [_need(COMMITMENTS, 0.8)]
    share = {COMMITMENTS: 1.0}

    for hit in (
        _hit(share=share, owner_involved=False),
        _hit(share=share, recipients=15),
    ):
        row = scoring.score(_candidate(hit), states, 0.0, CONFIG)
        assert row.value == pytest.approx(4.0 * 0.2)


def test_a_duplicate_of_a_taken_item_is_worth_nothing():
    row = scoring.score(
        _candidate(_hit(share={COMMITMENTS: 1.0})),
        [_need(COMMITMENTS, 0.8)],
        CONFIG.overlap_duplicate,
        CONFIG,
    )

    assert row.risk == pytest.approx(row.value)
    assert row.score == pytest.approx(-0.7)


def test_a_shorter_item_costs_less_to_read():
    short = scoring.item_cost(_hit(view="x" * 100), CONFIG)

    assert short == pytest.approx((50 + 100 / 3) / (50 + 700 / 3))


def test_equal_scores_go_to_the_newer_message_then_by_id():
    states = [_need(COMMITMENTS, 0.8)]
    share = {COMMITMENTS: 1.0}
    rows = [
        scoring.score(_candidate(hit), states, 0.0, CONFIG)
        for hit in (
            _hit("m-b", share=share, sent_at="2002-01-01T00:00:00Z"),
            _hit("m-c", share=share, sent_at="2002-02-01T00:00:00Z"),
            _hit("m-a", share=share, sent_at="2002-01-01T00:00:00Z"),
        )
    ]

    assert [row.id for row in scoring.best_first(rows)] == ["m-c", "m-a", "m-b"]


def test_queries_too_short_or_repeating_are_dropped():
    reading = needs.fallback().model_copy(
        update={
            "commitments": needs.NeedReading(
                likelihood=needs.Level.HIGH,
                queries=[
                    "Iroquois",
                    "capacity release",
                    "KeySpan bidder contact",
                    "bidder KeySpan contact",
                    "Boston Gas assignment",
                ],
            ),
            "tone": needs.NeedReading(
                likelihood=needs.Level.NONE, queries=["Liz Danehy history"]
            ),
        }
    )

    kept = scoring.clean_queries(reading, "Capacity release", None, CONFIG)

    assert kept[COMMITMENTS] == [
        "KeySpan bidder contact",
        "Boston Gas assignment",
    ]
    assert kept[needs.NeedKind.TONE] == []


def test_the_digest_changes_when_a_number_changes():
    other = CONFIG.model_copy(update={"p_raw": 0.9})

    assert CONFIG.digest() == scoring.ScoringConfig().digest()
    assert CONFIG.digest() != other.digest()
