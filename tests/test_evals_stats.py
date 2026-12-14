import pytest

from evals import stats


def test_cohen_kappa_matches_a_worked_example():
    # observed agreement 0.75, chance agreement 0.5: kappa 0.5
    assert stats.cohen_kappa([True, True, False, False], [True, False, False, False]) == pytest.approx(0.5)


def test_perfect_agreement_on_both_classes_is_kappa_one():
    assert stats.cohen_kappa([True, False, True], [True, False, True]) == 1.0


def test_kappa_is_undefined_when_both_raters_use_one_class_only():
    assert stats.cohen_kappa([True, True], [True, True]) is None


def test_kappa_is_zero_or_less_for_agreement_no_better_than_chance():
    assert stats.cohen_kappa([True, False, True, False], [True, True, False, False]) == pytest.approx(0.0)


def test_accuracy_and_spread():
    assert stats.accuracy([True, False, True, True], [True, True, True, True]) == 0.75
    assert stats.spread([0.8, 1.0, 0.9]) == {"mean": pytest.approx(0.9), "min": 0.8, "max": 1.0}
    assert stats.spread([]) == {"mean": None, "min": None, "max": None}


def test_kappa_needs_two_lists_of_the_same_length():
    with pytest.raises(ValueError):
        stats.cohen_kappa([True], [True, False])
