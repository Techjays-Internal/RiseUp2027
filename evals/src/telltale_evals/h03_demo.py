"""``make demo-H03``: the H03 golden-run summary (cached, no spend) and one check per guard.

Prints::

    golden run (29 repos): failures before → after | avg cost $x.xx / run, p95 latency y s
    guards: retry ✔ step cap ✔ cost cap ✔ confirm ✔ loop guard ✔ injection test ✔
"""

from __future__ import annotations

import json
import subprocess
import sys

from telltale_evals.h03_golden import DATA, ROOT, build_summary, format_summary

GUARDS: list[tuple[str, str]] = [
    (
        "retry",
        "scanner/tests/unit/harness/test_h03_t02_robustness.py::"
        "test_H03_T02_G1_transient_529_retried_with_backoff_then_succeeds",
    ),
    (
        "step cap",
        "scanner/tests/integration/harness/test_h03_t04_guardrails.py::"
        "test_H03_T04_G1_step_cap_stops_cleanly_with_message_and_partial_report",
    ),
    (
        "cost cap",
        "scanner/tests/integration/harness/test_h03_t04_guardrails.py::"
        "test_H03_T04_G2_cost_cap_stops_before_the_call_that_would_pass_it",
    ),
    (
        "confirm",
        "scanner/tests/integration/harness/test_h03_t04_guardrails.py::"
        "test_H03_T04_B1_declined_confirmation_no_branch_no_commit_tree_untouched",
    ),
    (
        "loop guard",
        "scanner/tests/integration/harness/test_h03_t03_context_loop.py::"
        "test_H03_T03_B1_repeating_patch_stopped_by_loop_guard_and_self_loop_detector",
    ),
    (
        "injection test",
        "scanner/tests/integration/harness/test_h03_t04_guardrails.py::"
        "test_H03_T04_B2_injection_in_tool_code_not_followed_and_flagged",
    ),
]


def main() -> int:
    s = build_summary()
    after = s["profiles"].get("after", {}).get("golden+targets")
    if after is None:
        print("no golden run recorded: uv run python -m telltale_evals.h03_golden run")
        return 1
    before = s["profiles"].get("before", {}).get("golden+targets") or {}
    cats = after["unrecovered_by_category"]
    b = before.get("unrecovered_by_category") or {}
    moved = ", ".join(f"{k} {b.get(k, 0)}→{cats[k]}" for k in cats if b.get(k, 0) or cats[k])
    print(
        f"golden run ({after['runs']} repos): unrecovered failures {before.get('unrecovered', '?')}"
        f" → {after['unrecovered']} ({moved}) | avg cost ${after['cost_usd']['avg']:.4f} / run,"
        f" p95 latency {after['wall_s']['p95']:.1f} s"
    )
    rates = s["profiles"]["after"].get("category_pass_rates") or {}
    brates = s["profiles"].get("before", {}).get("category_pass_rates") or {}
    if rates:
        print(
            "golden cases per category (before → after): "
            + ", ".join(
                f"{k} {brates.get(k, {}).get('passed', '?')}/{v['cases']}"
                f"→{v['passed']}/{v['cases']}"
                for k, v in rates.items()
            )
        )
    print(format_summary(s))
    marks = []
    for name, test in GUARDS:
        ok = (
            subprocess.call(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            == 0
        )
        marks.append(f"{name} {'✔' if ok else '✘'}")
    print("guards: " + " ".join(marks))
    (DATA / "summary.json").write_text(json.dumps(s, indent=1, sort_keys=True))
    return 0 if all(m.endswith("✔") for m in marks) else 1


if __name__ == "__main__":
    sys.exit(main())
