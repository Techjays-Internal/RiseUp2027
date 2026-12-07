from grades import average, letter_grade, passed


def test_letter_grade_boundaries():
    assert letter_grade(90) == "A"
    assert letter_grade(89) == "B"
    assert letter_grade(70) == "C"
    assert letter_grade(69) == "F"


def test_average():
    assert average([80, 90, 100]) == 90.0
    assert average([]) == 0.0


def test_average_rounding():
    assert average([1, 2]) == 1.5


def test_passed():
    assert passed([70, 70]) is True
    assert passed([60, 75]) is False
