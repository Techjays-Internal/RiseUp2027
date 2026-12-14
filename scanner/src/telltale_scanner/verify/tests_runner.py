"""Run the target's own tests (``pytest`` with a timeout) through a ``ComputeRuntime``.

The same run on the unpatched snapshot gives the baseline: tests that already fail there are
recorded as baseline failures and never blamed on the patch (M08-T03-B3).
"""

from __future__ import annotations

import tempfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_core.backends import ComputeRuntime, SandboxSpec
from telltale_scanner.verify.runtime import python_executable, pythonpath

NO_TESTS_EXIT = 5  # pytest: no tests collected


@dataclass
class TestRun:
    __test__ = False  # not a pytest class

    ran: bool  # a test suite exists and pytest ran
    passed: int = 0
    total: int = 0
    failed: list[str] = field(default_factory=list)  # test ids (failures + errors)
    timed_out: bool = False
    exit_code: int | None = None
    output_tail: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ran": self.ran,
            "passed": self.passed,
            "total": self.total,
            "failed": self.failed,
            "timed_out": self.timed_out,
            "exit_code": self.exit_code,
            "output_tail": self.output_tail[-4000:],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TestRun:
        return cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d})


def has_tests(root: Path) -> bool:
    for pattern in ("test_*.py", "*_test.py"):
        for p in root.rglob(pattern):
            if ".venv" not in p.parts and "site-packages" not in p.parts:
                return True
    return False


def _parse_junit(path: Path) -> tuple[int, int, list[str]]:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError):
        return 0, 0, []
    total = 0
    failed: list[str] = []
    for case in root.iter("testcase"):
        total += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed.append(f"{case.get('classname', '')}::{case.get('name', '')}")
    # collection errors appear as <testsuite errors="n"> without test cases
    for suite in root.iter("testsuite"):
        errors = int(suite.get("errors") or 0)
        counted = sum(1 for c in suite.iter("testcase") if c.find("error") is not None)
        for i in range(max(0, errors - counted)):
            failed.append(f"<collection error {i + 1}>")
            total += 1
    return total - len(failed), total, failed


def run_tests(runtime: ComputeRuntime, root: Path, timeout_s: int, name: str = "tests") -> TestRun:
    if not has_tests(root):
        return TestRun(ran=False)
    with tempfile.TemporaryDirectory(prefix="telltale-junit-") as tmp:
        junit = Path(tmp) / "junit.xml"
        spec = SandboxSpec(
            name=name,
            image="local",
            command=[
                python_executable(),
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "-o",
                "addopts=",
                f"--junitxml={junit}",
            ],
            workdir=str(root),
            env={
                "PYTHONPATH": pythonpath(root),
                "TELLTALE__SDK__EXPORTER": "none",  # an init() hit by a test exports nothing
            },
            timeout_s=timeout_s,
        )
        result = _run(runtime, spec)
        passed, total, failed = _parse_junit(junit)
    if result.exit_code == NO_TESTS_EXIT and total == 0:
        return TestRun(ran=False, exit_code=result.exit_code, output_tail=result.logs_tail)
    if result.timed_out:
        failed = [*failed, "<timeout>"]
    return TestRun(
        ran=True,
        passed=passed,
        total=total,
        failed=failed,
        timed_out=result.timed_out,
        exit_code=result.exit_code,
        output_tail=result.logs_tail,
    )


def _run(runtime: ComputeRuntime, spec: SandboxSpec):  # noqa: ANN202 - SandboxResult
    handle = runtime.start(spec)
    try:
        return runtime.wait(handle, spec.timeout_s)
    finally:
        runtime.cleanup([handle])


def new_failures(baseline: TestRun | None, patched: TestRun) -> list[str]:
    """Failures caused by the patch: failing now, not failing before."""
    before = set(baseline.failed) if baseline is not None else set()
    return [f for f in patched.failed if f not in before]
