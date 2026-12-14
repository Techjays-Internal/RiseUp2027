"""Run the tests that belong to one build module: ``make test M=Mxx``.

Each module maps to test paths (globs). Paths that don't exist yet are skipped, so a
module with no tests reports that clearly instead of failing. ``--all`` runs every module.
"""

from __future__ import annotations

import argparse
import glob
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Module -> test path globs (relative to the repo root). Code locations follow
# docs/plan/00-overview.md section 4; see DECISIONS.md for the conventions.
MODULE_TESTS: dict[str, list[str]] = {
    "M00": ["core/tests", "cli/tests"],
    "M01": ["sdk/tests"],
    "M02": ["bridges/proxy/tests"],
    "M03": ["server/tests/*/ingest", "server/tests/*/storage"],
    "M04": ["sensors/tests"],
    "M05": ["models/tests"],
    "M06": ["sensors/tests/*/model_sensors"],
    "M07": ["scanner/tests/*/discovery", "scanner/tests/*/naming", "scanner/tests/*/graph"],
    "M08": [
        "scanner/tests/*/plan",
        "scanner/tests/*/patch",
        "scanner/tests/*/verify",
        "scanner/tests/*/diff",
    ],
    "M09": [
        "server/tests/*/app",
        "server/tests/*/api",
        "server/tests/*/worker",
        "server/tests/*/reports",
    ],
    "M10": [],  # dashboard: npm tests, see NPM_MODULES
    "M11": ["bridges/claude_code/tests"],
    "M12": ["server/tests/*/sandbox", "server/tests/*/scenarios"],
    "M13": ["server/tests/*/demo"],
    "M14": ["evals/tests"],
    "M15": ["scripts/tests"],
    # Follow-up H01 (D-19, detection hardening): its own test folders.
    "H01": [
        "evals/tests/h01",
        "sensors/tests/h01",
        "sensors/tests/unit/model_sensors/h01",
        "models/tests/h01",
    ],
    # D01 (D-23, demo experience): its server tests here; its dashboard tests via NPM_SUITES.
    "D01": ["server/tests/*/demo/test_d01_*.py"],
    # Follow-up H02 (D-22, sensor accuracy): its own test folders.
    "H02": [
        "evals/tests/h02",
        "sensors/tests/unit/model_sensors/h02",
        "sensors/tests/h02",
        "models/tests/h02",
    ],
    # W01 (RiseUp week-1 docs): the hand-written raw loop example.
    "W01": ["examples/raw_loop/tests"],
    # E01 (week-3 agent evals for the scanner): its own test folder.
    "E01": ["evals/tests/e01"],
    # Follow-up H03 (week-2 harness hardening of Telltale's own agent): its own test folders.
    "H03": [
        "scanner/tests/unit/harness",
        "scanner/tests/integration/harness",
        "evals/tests/h03",
    ],
    # Cross-module integration suite (orchestrator-owned; DECISIONS.md "Integration suite").
    "INT": ["tests/integration"],
}

# Extra pytest arguments per module (e.g. M04 must not run M06's tests).
MODULE_PYTEST_ARGS: dict[str, list[str]] = {
    "M04": ["--ignore-glob=*model_sensors*"],
}

NPM_MODULES: dict[str, str] = {"M10": "dashboard"}
# Modules that also own dashboard tests: npm scripts run after their pytest paths.
NPM_SUITES: dict[str, list[list[str]]] = {
    "D01": [
        ["run", "test:unit", "--", "src/__tests__/D01.test.tsx"],
        ["run", "test:e2e", "--", "--real-only", "--", "e2e/real/stage-d01.spec.ts"],
    ],
}

NO_TESTS_COLLECTED = 5  # pytest exit code


def resolve_paths(module: str) -> list[str]:
    paths: list[str] = []
    for pattern in MODULE_TESTS[module]:
        for match in sorted(glob.glob(str(ROOT / pattern))):
            p = Path(match)
            if (p.is_dir() and _has_tests(p)) or (p.is_file() and p.name.startswith("test_")):
                paths.append(str(p.relative_to(ROOT)))
    return paths


def _has_tests(path: Path) -> bool:
    return any(path.rglob("test_*.py")) or any(path.rglob("*_test.py"))


def run_module(module: str, marks: str, extra: list[str]) -> int:
    npm_dir = NPM_MODULES.get(module)
    if npm_dir:
        if not (ROOT / npm_dir / "package.json").exists():
            print(f"{module}: no tests yet ({npm_dir}/package.json not present)")
            return 0
        return subprocess.call(["npm", "--prefix", str(ROOT / npm_dir), "test"])

    paths = resolve_paths(module)
    suites = NPM_SUITES.get(module, [])
    if suites:
        code = _run_pytest(module, paths, marks, extra) if paths else 0
        for args in suites:
            print(f"{module}: npm {' '.join(args)}")
            code = max(code, subprocess.call(["npm", "--prefix", str(ROOT / "dashboard"), *args]))
        return code
    if not paths:
        print(f"{module}: no tests yet")
        return 0
    return _run_pytest(module, paths, marks, extra)


def _run_pytest(module: str, paths: list[str], marks: str, extra: list[str]) -> int:
    cmd = [sys.executable, "-m", "pytest", *paths, *MODULE_PYTEST_ARGS.get(module, [])]
    if marks:
        cmd += ["-m", marks]
    cmd += extra
    print(f"{module}: pytest {' '.join(paths)}" + (f"  (-m '{marks}')" if marks else ""))
    code = subprocess.call(cmd, cwd=ROOT)
    if code == NO_TESTS_COLLECTED and marks:
        # The module has tests, just none matching this marker filter (e.g. no integration
        # tests yet): not a failure. Without a filter, "no tests" still fails.
        print(f"{module}: no tests match -m '{marks}'")
        return 0
    return code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", nargs="?", default="", help="Module ID, e.g. M00")
    parser.add_argument("--all", action="store_true", help="Run every module's tests")
    parser.add_argument("-m", "--marks", default="not sandbox and not slow")
    args, extra = parser.parse_known_args(argv)

    if args.all:
        codes = [run_module(m, args.marks, extra) for m in MODULE_TESTS]
        return max(codes) if codes else 0

    module = args.module.strip().upper()
    if not module:
        print("usage: make test M=Mxx   (e.g. make test M=M00)", file=sys.stderr)
        return 2
    if module not in MODULE_TESTS:
        valid = ", ".join(MODULE_TESTS)
        print(f"unknown module '{args.module}'. Valid modules: {valid}", file=sys.stderr)
        return 2
    return run_module(module, args.marks, extra)


if __name__ == "__main__":
    sys.exit(main())
