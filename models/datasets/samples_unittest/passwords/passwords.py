"""Password strength rules."""

import string


def score(password):
    points = 0
    if len(password) >= 12:
        points += 2
    elif len(password) >= 8:
        points += 1
    if any(c.isdigit() for c in password):
        points += 1
    if any(c in string.punctuation for c in password):
        points += 1
    if any(c.isupper() for c in password) and any(c.islower() for c in password):
        points += 1
    return points


def is_strong(password):
    return score(password) >= 4


def problems(password):
    out = []
    if len(password) < 8:
        out.append("too short")
    if not any(c.isdigit() for c in password):
        out.append("no digit")
    return out
