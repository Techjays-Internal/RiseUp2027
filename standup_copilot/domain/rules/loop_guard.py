"""Harness rule: detect an agent repeating the exact same tool call.

The first ``allowed`` identical calls run normally; later repeats are refused
with a message the model can act on, so a looping agent changes course
instead of burning its step budget.
"""
import json
from collections import Counter


class RepeatGuard:
    def __init__(self, allowed: int = 1) -> None:
        self._allowed = allowed
        self._seen: Counter[str] = Counter()

    @staticmethod
    def _key(name: str, args: dict | None) -> str:
        return name + ":" + json.dumps(args, sort_keys=True, default=str)

    def check(self, name: str, args: dict | None) -> str | None:
        """Record the call; return a refusal message when it is a repeat."""
        key = self._key(name, args)
        self._seen[key] += 1
        if self._seen[key] <= self._allowed:
            return None
        return (f"repeated call: {name} was already called with these exact arguments "
                "and returned the same result. Use what you have, try different "
                "arguments, or submit.")

    @property
    def repeats(self) -> int:
        return sum(max(0, n - self._allowed) for n in self._seen.values())
