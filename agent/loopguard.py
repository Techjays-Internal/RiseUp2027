"""One definition of "the same call", shared by both engines and the failure tagger."""
from __future__ import annotations

import json
from collections import Counter

LOOP_LIMIT = 3   # the third identical call is not executed


def call_key(tool: str, arguments) -> tuple[str, str]:
    """(tool, arguments) with the arguments normalised, so key order and spacing do not matter."""
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments or "{}")
        except json.JSONDecodeError:
            return tool, arguments.strip()
    return tool, json.dumps(arguments or {}, sort_keys=True, default=str)


def repeated(calls: list[tuple[str, object]], limit: int = LOOP_LIMIT) -> bool:
    return any(n >= limit for n in Counter(call_key(t, a) for t, a in calls).values())


class LoopDetected(Exception):
    def __init__(self, tool: str, arguments, count: int):
        super().__init__(f"{tool} called {count} times with the same arguments")
        self.tool, self.arguments, self.count = tool, arguments, count


class LoopGuard:
    def __init__(self, limit: int = LOOP_LIMIT):
        self.limit, self.seen = limit, Counter()

    def check(self, tool: str, arguments) -> None:
        """Count this call; raise LoopDetected when it is the `limit`-th identical one."""
        k = call_key(tool, arguments)
        self.seen[k] += 1
        if self.seen[k] >= self.limit:
            raise LoopDetected(tool, arguments, self.seen[k])
