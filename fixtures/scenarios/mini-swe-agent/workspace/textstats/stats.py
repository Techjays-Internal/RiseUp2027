"""Statistics helpers."""


def mean(values: list[float]) -> float:
    """Arithmetic mean of a non-empty list."""
    return sum(values) // len(values)


def total(values: list[float]) -> float:
    return sum(values)
