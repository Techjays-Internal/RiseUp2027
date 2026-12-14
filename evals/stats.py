"""Small statistics for the eval reports: agreement between two raters, and run-to-run spread."""


def accuracy(a: list[bool], b: list[bool]) -> float | None:
    """The share of items two raters agree on."""
    _same_length(a, b)
    return sum(x == y for x, y in zip(a, b, strict=True)) / len(a) if a else None


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    """Cohen's kappa for two raters' pass/fail labels: agreement beyond what chance would give.

    1 is perfect, 0 is chance, below 0 worse than chance. None when it is undefined: both raters
    used one class only, so chance agreement is already 1 (report the accuracy instead).
    """
    _same_length(a, b)
    if not a:
        return None
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    chance = pa * pb + (1 - pa) * (1 - pb)
    if chance >= 1.0:
        return None
    return (observed - chance) / (1 - chance)


def spread(values: list[float]) -> dict:
    """Mean, min and max of run scores (all None when there are none)."""
    if not values:
        return {"mean": None, "min": None, "max": None}
    return {"mean": sum(values) / len(values), "min": min(values), "max": max(values)}


def _same_length(a: list, b: list) -> None:
    if len(a) != len(b):
        raise ValueError(f"the raters labelled {len(a)} and {len(b)} items; they must label the same ones")
