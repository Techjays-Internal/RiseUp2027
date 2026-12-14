"""How often the judge agrees with the human, beyond chance (Cohen's kappa)."""
from collections.abc import Sequence
from dataclasses import dataclass

LABELS = ("supported", "unsupported")


@dataclass(frozen=True)
class Agreement:
    n: int
    agree: int
    kappa: float | None  # None when it is undefined (every label the same on both sides)
    # confusion counts, judge vs human
    both_supported: int
    both_unsupported: int
    judge_supported_human_not: int  # the judge missed an error (lenient)
    judge_unsupported_human_not: int  # the judge flagged a fine claim (strict)

    @property
    def accuracy(self) -> float:
        return self.agree / self.n if self.n else 0.0


def agreement(pairs: Sequence[tuple[str, str]]) -> Agreement:
    """``pairs``: (human, judge) labels, each "supported" or "unsupported"."""
    pairs = [(h, j) for h, j in pairs if h in LABELS and j in LABELS]
    n = len(pairs)
    ss = sum(h == j == "supported" for h, j in pairs)
    uu = sum(h == j == "unsupported" for h, j in pairs)
    ju = sum(h == "supported" and j == "unsupported" for h, j in pairs)
    js = sum(h == "unsupported" and j == "supported" for h, j in pairs)
    kappa = None
    if n:
        po = (ss + uu) / n
        h_s = (ss + ju) / n  # human said supported
        j_s = (ss + js) / n  # judge said supported
        pe = h_s * j_s + (1 - h_s) * (1 - j_s)
        kappa = (po - pe) / (1 - pe) if pe < 1 else None
    return Agreement(n, ss + uu, kappa, ss, uu, js, ju)
