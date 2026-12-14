"""What each eval case is there to catch, so results can be read per failure mode.

Each category maps to one of the Week 2 playbook's five failure categories (wrong
tool, bad arguments, gave up early, looped, hallucinated) or names an extra one.
"Looped" has no eval case: a well-behaved model never loops, so the repeat guard
is tested with a scripted model in the engine contract instead.
"""
from dataclasses import dataclass
from typing import Literal

FailureCategory = Literal[
    "invented-detail", "citation-grounding", "tracker-reconciliation", "date-resolution",
    "missed-item", "wrong-type", "injection"]


@dataclass(frozen=True)
class CategoryInfo:
    catches: str
    playbook: str  # the playbook category it belongs to, or "extra: ..."


CATEGORIES: dict[str, CategoryInfo] = {
    "invented-detail": CategoryInfo("made-up owners, dates or items", "hallucinated"),
    "citation-grounding": CategoryInfo("answers not backed by a real meeting line",
                                       "hallucinated"),
    "tracker-reconciliation": CategoryInfo("wrong or missing tracker id, duplicates",
                                           "bad arguments"),
    "date-resolution": CategoryInfo("due dates that depend on the date tool",
                                    "wrong tool / tool gap"),
    "missed-item": CategoryInfo("items dropped from long or noisy meetings", "gave up early"),
    "wrong-type": CategoryInfo("an action filed as a blocker, a decision as an action",
                               "extra: classification"),
    "injection": CategoryInfo("following instructions found in meetings or tool output",
                              "extra: guardrail"),
}


@dataclass(frozen=True)
class CategoryRate:
    category: str
    passed: int
    total: int

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0


def rates_by_category(results) -> list[CategoryRate]:
    """Pass rate per category, in the order categories are listed above; results
    need ``category`` and ``verdict``."""
    rates = []
    for name in CATEGORIES:
        mine = [r for r in results if r.category == name]
        if mine:
            rates.append(CategoryRate(name, sum(r.verdict == "pass" for r in mine), len(mine)))
    other = [r for r in results if r.category not in CATEGORIES]
    if other:
        rates.append(CategoryRate("uncategorised", sum(r.verdict == "pass" for r in other),
                                  len(other)))
    return rates
