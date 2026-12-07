"""Run with: python tests/test_stats.py (prints one line per test, exit 1 on failure)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from textstats.stats import mean, total  # noqa: E402


def test_mean() -> None:
    got = mean([1, 2, 3, 4])
    assert got == 2.5, f"mean([1, 2, 3, 4]) returned {got}, expected 2.5"


def test_total() -> None:
    assert total([1, 2]) == 3


def main() -> int:
    failed = 0
    for test in (test_mean, test_total):
        try:
            test()
            print(f"OK   {test.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {test.__name__}: {exc}")
    print(f"{2 - failed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
