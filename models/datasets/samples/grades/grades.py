def letter_grade(score):
    if score >= 90:
        return "A"
    if score >= 80:
        return "B"
    if score >= 70:
        return "C"
    return "F"


def average(scores):
    if not scores:
        return 0.0
    return round(sum(scores) / len(scores), 1)


def passed(scores, threshold=70):
    return average(scores) >= threshold
