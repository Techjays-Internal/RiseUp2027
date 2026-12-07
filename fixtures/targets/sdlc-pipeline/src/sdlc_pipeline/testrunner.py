"""Run unittest tests and print a short, stable report (no timings, no file paths), so agents
see the same text for the same result.

    python -m sdlc_pipeline.testrunner tests/test_pricing.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


def _load(target: str) -> unittest.TestSuite:
    p = Path(target)
    loader = unittest.TestLoader()
    if p.is_dir():
        return loader.discover(str(p), top_level_dir=".")
    if p.is_file():
        name = ".".join(p.with_suffix("").parts)
        return loader.loadTestsFromName(name)
    raise SystemExit(f"no such test file or folder: {target}")


class _Result(unittest.TestResult):
    def __init__(self) -> None:
        super().__init__()
        self.lines: list[str] = []

    def addSuccess(self, test: unittest.TestCase) -> None:  # noqa: N802
        super().addSuccess(test)
        self.lines.append(f"{test.id()} ... ok")

    def addFailure(self, test: unittest.TestCase, err) -> None:  # noqa: N802, ANN001
        super().addFailure(test, err)
        self.lines.append(f"{test.id()} ... FAIL: {err[0].__name__}: {err[1]}")

    def addError(self, test: unittest.TestCase, err) -> None:  # noqa: N802, ANN001
        super().addError(test, err)
        self.lines.append(f"{test.id()} ... ERROR: {err[0].__name__}: {err[1]}")

    def addSkip(self, test: unittest.TestCase, reason: str) -> None:  # noqa: N802
        super().addSkip(test, reason)
        self.lines.append(f"{test.id()} ... skipped: {reason}")


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    sys.path.insert(0, ".")
    suite = _load(args[0] if args else "tests")
    result = _Result()
    suite.run(result)
    for line in result.lines:
        print(line)
    bad = len(result.failures) + len(result.errors)
    print(
        f"{result.testsRun} tests: {result.testsRun - bad - len(result.skipped)} passed, "
        f"{bad} failed, {len(result.skipped)} skipped"
    )
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
