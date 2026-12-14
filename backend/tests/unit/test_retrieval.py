import pytest

from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval


def _hits(*ids: str) -> list[retrieval.Hit]:
    return [
        retrieval.Hit(message_id=one, rank=rank, score=1.0 / rank)
        for rank, one in enumerate(ids, start=1)
    ]


def test_a_mail_on_both_lists_beats_the_top_of_one_list():
    fused = retrieval.fuse(_hits("m-a", "m-both"), _hits("m-b", "m-both"))

    assert [hit.message_id for hit in fused] == ["m-both", "m-a", "m-b"]
    assert fused[0].score == pytest.approx(2 / 62)
    assert (fused[0].text_rank, fused[0].vector_rank) == (2, 2)


def test_the_score_is_the_sum_of_one_over_sixty_plus_rank():
    fused = retrieval.fuse(_hits("m-a", "m-b", "m-c"), _hits("m-c"))

    by_id = {hit.message_id: hit for hit in fused}
    assert by_id["m-c"].score == pytest.approx(1 / 63 + 1 / 61)
    assert by_id["m-a"].score == pytest.approx(1 / 61)
    assert by_id["m-a"].vector_rank is None


def test_equal_scores_are_ordered_by_message_id():
    # Each is first on one path, so their scores are equal.
    one = retrieval.fuse(_hits("m-z"), _hits("m-a"))
    other = retrieval.fuse(_hits("m-a"), _hits("m-z"))

    assert [hit.message_id for hit in one] == ["m-a", "m-z"]
    assert [hit.message_id for hit in other] == ["m-a", "m-z"]
    assert [hit.rank for hit in one] == [1, 2]


def test_the_order_of_the_input_lists_does_not_matter():
    text = _hits("m-a", "m-b", "m-c")
    vector = _hits("m-c", "m-d")

    assert retrieval.fuse(text, vector) == retrieval.fuse(
        list(reversed(text)), list(reversed(vector))
    )


def test_only_the_limit_is_kept_and_ranks_start_at_one():
    fused = retrieval.fuse(_hits("m-a", "m-b", "m-c"), [], limit=2)

    assert [(hit.message_id, hit.rank) for hit in fused] == [
        ("m-a", 1),
        ("m-b", 2),
    ]


def test_one_empty_path_leaves_the_other_paths_order():
    fused = retrieval.fuse([], _hits("m-b", "m-a"))

    assert [hit.message_id for hit in fused] == ["m-b", "m-a"]
    assert all(hit.text_rank is None for hit in fused)


def test_nothing_found_gives_nothing():
    assert retrieval.fuse([], []) == []


# --- What a search hands back is held to its own ranking (T07.2) ------------


def _message(message_id: str, sent_at: str = "2002-01-05T10:00:00Z"):
    return mail.Message(
        id=message_id,
        thread_id="t-1",
        sent_at=sent_at,
        sender="a@example.com",
        to=("b@example.com",),
        cc=(),
        subject="s",
        body="Some text.",
        quoted="",
    )


CUTOFF = "2002-02-01T09:00:00Z"


def _eligible(**changes: object) -> retrieval.Eligibility:
    fields: dict[str, object] = {
        "mailbox": "box",
        "access_scopes": ("owner",),
        "cutoff": CUTOFF,
    }
    return retrieval.Eligibility.model_validate(fields | changes)


def test_fetched_mail_is_used_in_rank_order_whatever_order_it_came_in():
    fused = retrieval.fuse(_hits("m-a", "m-b", "m-c"), [])
    fetched = [_message("m-c"), _message("m-a"), _message("m-b")]

    kept, problems = retrieval.usable(fused, fetched, _eligible())

    assert [one.id for one in kept] == ["m-a", "m-b", "m-c"]
    assert problems == []


def test_what_a_search_may_not_hand_back_is_left_out_and_named():
    fused = retrieval.fuse(
        _hits("m-a", "m-late", "m-trigger", "m-outside", "m-gone"), []
    )
    fetched = [
        _message("m-unranked"),
        _message("m-a"),
        _message("m-a"),
        _message("m-late", CUTOFF),
        _message("m-trigger"),
        _message("m-outside"),
    ]
    eligible = _eligible(
        excluded_ids=("m-trigger",),
        snapshot_ids=("m-a", "m-late", "m-trigger", "m-gone"),
    )

    kept, problems = retrieval.usable(fused, fetched, eligible)

    assert [one.id for one in kept] == ["m-a"]
    assert problems == [
        "m-unranked was returned and no search ranked it",
        "m-a was returned twice",
        f"m-late was sent at {CUTOFF}, not before the cutoff",
        "m-trigger is excluded and was returned",
        "m-outside is outside the snapshot",
        "m-gone was ranked and not returned",
    ]


def test_mail_sent_just_before_the_cutoff_is_used():
    fused = retrieval.fuse(_hits("m-a"), [])
    before = _message("m-a", "2002-02-01T08:59:59Z")

    kept, problems = retrieval.usable(fused, [before], _eligible())

    assert (kept, problems) == ([before], [])


def test_with_no_cutoff_and_no_snapshot_only_the_ranking_holds():
    fused = retrieval.fuse(_hits("m-a"), [])
    fetched = [_message("m-a", "2030-01-01T00:00:00Z"), _message("m-b")]

    kept, problems = retrieval.usable(fused, fetched, _eligible(cutoff=None))

    assert [one.id for one in kept] == ["m-a"]
    assert problems == ["m-b was returned and no search ranked it"]
