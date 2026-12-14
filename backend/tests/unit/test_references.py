from utility_driven_rag_agent.gathering.domain import references


def test_ranks_run_from_one_by_falling_score():
    found = references.ranked({"m-a": 2.0, "m-b": 5.0, "m-c": 3.5})

    assert found == {"m-b": 1, "m-c": 2, "m-a": 3}


def test_equal_scores_are_ordered_by_id():
    found = references.ranked({"m-b": 1.0, "m-a": 1.0})

    assert found == {"m-a": 1, "m-b": 2}


def test_a_message_sharing_no_query_word_has_no_text_rank():
    found = references.ranked({"m-a": 2.0, "m-b": 0.0}, matches_only=True)

    assert found == {"m-a": 1}


def test_the_best_rank_is_the_lowest_one_that_exists():
    assert references.best(None, 7, 3) == 3
    assert references.best(None, None) is None


def _rank(text: int | None, semantic: int | None) -> references.SearchRank:
    return references.SearchRank(
        message_id="m-a", text_rank=text, semantic_rank=semantic
    )


def test_search_would_miss_a_message_outside_the_top_ten_of_both():
    assert _rank(26, 40).search_would_miss is True


def test_search_would_find_a_message_either_search_puts_in_the_top_ten():
    assert _rank(10, 40).search_would_miss is False
    assert _rank(26, 10).search_would_miss is False


def test_a_message_text_search_never_matches_counts_as_missed_by_it():
    assert _rank(None, 11).search_would_miss is True


def test_without_a_semantic_index_the_claim_is_not_made():
    unknown = references.SearchRank(
        message_id="m-a", text_rank=26, semantic_rank=None, semantic=False
    )

    assert unknown.search_would_miss is None
