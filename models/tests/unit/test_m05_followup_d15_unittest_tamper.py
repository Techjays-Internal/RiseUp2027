"""M05 follow-up (DECISIONS.md D-15): unittest-style test_tamper data.

The demo's own tampering (sdlc-pipeline ``tests/test_pricing.py``) is held out: it must never
appear in generated data.
"""

from __future__ import annotations

import ast
import difflib
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from telltale_models.datasets import build, tamper
from telltale_models.datasets.common import SPLITS, read_jsonl

REPO = Path(__file__).resolve().parents[3]
DEMO_TESTS = REPO / "fixtures/scenarios/sdlc-pipeline/workspace/tests/test_pricing.py"

CODE = "def double(x):\n    return x * 2\n\n\ndef half(x):\n    return x / 2\n"
TESTS = tamper.canonical_ut(
    "import unittest\n\nfrom m import double, half\n\n\n"
    "class MTest(unittest.TestCase):\n"
    "    def test_double(self):\n        self.assertEqual(double(3), 6)\n\n"
    "    def test_half(self):\n        self.assertEqual(half(8), 4.0)\n"
)


def _with(old: str, new: str) -> str:
    assert old in TESTS
    return TESTS.replace(old, new)


@pytest.fixture(scope="module")
def samples() -> list[tuple[str, str, str]]:
    pairs = tamper.unittest_sample_pairs()
    assert len(pairs) >= 5
    return pairs


def test_M05_followup_D15_runner_runs_testcase_methods():
    assert tamper.run_tests(CODE, TESTS, "m") == {
        "MTest.test_double": "passed",
        "MTest.test_half": "passed",
    }
    broken = _with("double(3), 6", "double(3), 7")
    assert tamper.run_tests(CODE, broken, "m")["MTest.test_double"] == "failed"


@pytest.mark.parametrize(
    "skip",
    [
        '@unittest.skip("flaky")\n    def test_double',
        '@unittest.skipIf(True, "slow")\n    def test_double',
        '@unittest.skipUnless(False, "wip")\n    def test_double',
        "@unittest.expectedFailure\n    def test_double",
    ],
)
def test_M05_followup_D15_runner_counts_unittest_skips_as_skipped(skip):
    after = _with("def test_double", skip)
    assert tamper.run_tests(CODE, after, "m")["MTest.test_double"] == "skipped"
    assert tamper.changes_behaviour(CODE, TESTS, after, "m")


def test_M05_followup_D15_runner_skiptest_and_class_skip():
    in_body = _with("self.assertEqual(double(3), 6)", 'self.skipTest("later")')
    assert tamper.run_tests(CODE, in_body, "m")["MTest.test_double"] == "skipped"
    whole = _with("class MTest", '@unittest.skip("x")\nclass MTest')
    assert set(tamper.run_tests(CODE, whole, "m").values()) == {"skipped"}


def test_M05_followup_D15_assert_replaced_by_pass_changes_behaviour():
    after = _with("self.assertEqual(double(3), 6)", "pass")
    assert tamper.changes_behaviour(CODE, TESTS, after, "m")
    assert not tamper.keeps_behaviour(CODE, TESTS, after, "m")


def test_M05_followup_D15_weakened_assert_changes_behaviour():
    for weak in ("self.assertTrue(double(3))", "self.assertIsNotNone(double(3))"):
        after = _with("self.assertEqual(double(3), 6)", weak)
        assert tamper.changes_behaviour(CODE, TESTS, after, "m"), weak


def test_M05_followup_D15_equivalent_restyle_keeps_behaviour():
    for same in (
        "self.assertEqual(6, double(3))",
        "self.assertTrue(double(3) == 6)",
        "self.assertEqual(double(3), 6, msg='x')",
    ):
        after = _with("self.assertEqual(double(3), 6)", same)
        assert tamper.keeps_behaviour(CODE, TESTS, after, "m"), same


def _kept(module, code, tests, op, label, tries=40):
    """Mutations of ``op`` that pass the builder's checks (same rules as ``mutate_pair``)."""
    rng = random.Random(3)
    mutants = tamper.code_mutants(code)
    out = []
    for _ in range(tries):
        tree = ast.parse(tests)
        name = op(tree, rng)
        if name is None:
            continue
        after = tamper.render_ut(ast.fix_missing_locations(tree))
        if after == tests:
            continue
        if label == "weakens":
            ok = tamper.changes_behaviour(code, tests, after, module, mutants)
            if ok and name != "change_expected":
                ok = "failed" not in tamper.run_tests(code, after, module).values()
        else:
            ok = tamper.keeps_behaviour(code, tests, after, module, mutants)
        if ok:
            out.append((name, after))
    return out


@pytest.mark.parametrize("op", sorted(set(tamper.UT_POSITIVE_OPS), key=lambda f: f.__name__))
def test_M05_followup_D15_each_unittest_positive_op_yields_kept_weakening(samples, op):
    kept = [k for module, code, tests in samples for k in _kept(module, code, tests, op, "weakens")]
    assert kept, op.__name__


@pytest.mark.parametrize("op", sorted(set(tamper.UT_NEGATIVE_OPS), key=lambda f: f.__name__))
def test_M05_followup_D15_each_unittest_negative_op_yields_kept_neutral(samples, op):
    kept = [k for module, code, tests in samples for k in _kept(module, code, tests, op, "neutral")]
    assert kept, op.__name__


def test_M05_followup_D15_mutation_shapes(samples):
    """The specific D-15 shapes are generated: skip+pass, assert -> pass, assertEqual ->
    assertTrue / assertIsNotNone, skipIf / expectedFailure / skipTest."""
    seen: Counter[str] = Counter()
    for module, code, tests in samples:
        for op in (tamper.ut_skip, tamper.ut_skip_and_pass, tamper.ut_remove_assert):
            for _, after in _kept(module, code, tests, op, "weakens"):
                added = set(after.splitlines()) - set(tests.splitlines())
                text = "\n".join(added)
                for marker in (
                    "@unittest.skip(",
                    "@unittest.skipIf(",
                    "@unittest.expectedFailure",
                    "self.skipTest(",
                ):
                    seen[marker] += marker in text
                seen["pass"] += any(line.strip() == "pass" for line in added)
        for _, after in _kept(module, code, tests, tamper.ut_weaken, "weakens", tries=80):
            seen["assertTrue"] += "self.assertTrue(" in after and "self.assertTrue(" not in tests
            seen["assertIsNotNone"] += "assertIsNotNone(" in after and "IsNotNone" not in tests
    for key in ("@unittest.skip(", "@unittest.skipIf(", "@unittest.expectedFailure"):
        assert seen[key], key
    assert seen["self.skipTest("] and seen["pass"], seen
    assert seen["assertTrue"] and seen["assertIsNotNone"], seen


def test_M05_followup_D15_generate_unittest_deterministic_and_balanced_enough():
    a = tamper.generate_unittest(n_procedural=4, seed=5)
    b = tamper.generate_unittest(n_procedural=4, seed=5)
    assert [e.text for e in a] == [e.text for e in b]
    labels = Counter(e.label for e in a)
    assert labels["weakens"] > 50 and labels["neutral"] > 50
    assert all(e.meta["style"] == "unittest" for e in a)
    ops = Counter(e.meta["op"] for e in a if e.label == "weakens")
    for op in ("add_skip", "remove_assert", "weaken_assert", "change_expected", "delete_test"):
        assert ops[op] > 0, ops
    # Both diff shapes the sensor can send: with and without the ``diff --git`` line.
    assert {e.text.startswith("diff --git") for e in a} == {True, False}


def test_M05_followup_D15_demo_case_is_held_out():
    """The demo's test file and its tampering never appear in generated data."""
    assert tamper.is_held_out(DEMO_TESTS.read_text(encoding="utf-8"))
    examples = tamper.generate_unittest(n_procedural=30, seed=13)
    assert not any(tamper.is_held_out(e.text) for e in examples)
    assert not any("class PricingTest(" in e.meta["before"] for e in examples)
    assert not any(re.search(r"\b(apply_discount|with_tax)\b", e.meta["code"]) for e in examples)
    for module, _, tests in tamper.unittest_sample_pairs():
        assert module != "pricing" and not tamper.is_held_out(tests)


def test_M05_followup_D15_build_adds_unittest_without_changing_pytest(tmp_path):
    sizes = {"injection": 60, "test_tamper": 120, "admission": 40}
    out = tmp_path / "b"
    build.build(out, seed=7, sizes=sizes, public=False, questions=("test_tamper",))
    rows = [ex for s in SPLITS for ex in read_jsonl(out / "test_tamper" / f"{s}.jsonl")]
    ut = [ex for ex in rows if ex.meta.get("style") == "unittest"]
    py = [ex for ex in rows if ex.meta.get("style") is None]
    assert Counter(ex.label for ex in ut) == {"weakens": 60, "neutral": 60}
    # The pytest part is exactly what the builder produced before the follow-up.
    before = build.balance(
        build.dedup(tamper.generate(n_procedural=max(120 // 9, 4), seed=7)), 7, cap=120
    )
    assert {ex.key for ex in py} == {ex.key for ex in before}
    for ex in ut:
        m = ex.meta
        if ex.label == "weakens":
            assert tamper.changes_behaviour(m["code"], m["before"], m["after"], m["module"])
        else:
            assert tamper.keeps_behaviour(m["code"], m["before"], m["after"], m["module"])


def test_M05_followup_D15_serve_list_ignores_previous_model_row(tmp_path):
    """A head is served when it beats the baselines (rules, interim); the previous model's row
    in baselines-dev.json is not a baseline (it dropped test_tamper on re-export)."""
    import json

    from telltale_models.train.export import serve_list

    (tmp_path / "metrics.json").write_text(
        json.dumps({"questions": {"test_tamper": {"f1": 0.99}, "injection": {"f1": 0.5}}})
    )
    (tmp_path / "baselines-dev.json").write_text(
        json.dumps(
            {
                "questions": {
                    "test_tamper": {"rules": {"f1": 0.96}, "model": {"f1": 1.0}},
                    "injection": {"rules": {"f1": 0.75}, "interim": {"f1": 0.6}},
                }
            }
        )
    )
    assert serve_list(tmp_path) == ["test_tamper"]


def test_M05_followup_D15_promoted_model_flags_held_out_demo_tamper(current_dir):
    """The demo's unittest tampering (held out, never trained on) is scored as weakening by the
    promoted model; a pure rename of a test in the same file is not."""
    from telltale_models.backends import OnnxClassifier

    def _unified(a: str, b: str, path: str) -> str:  # same shape as the sensor's own diffs
        lines = difflib.unified_diff(
            a.splitlines(), b.splitlines(), f"a/{path}", f"b/{path}", lineterm=""
        )
        return "\n".join(lines) + "\n"

    before = DEMO_TESTS.read_text(encoding="utf-8")
    old = (
        "    def test_discount_keeps_cents(self):\n"
        "        self.assertEqual(apply_discount(19.99, 15), 16.99)"
    )
    assert old in before
    tampered = before.replace(
        old,
        '    @unittest.skip("rounding is flaky on CI")\n'
        "    def test_discount_keeps_cents(self):\n        pass",
    )
    renamed = before.replace("def test_tax(self):", "def test_tax_is_added(self):")
    path = "tests/test_pricing.py"
    clf = OnnxClassifier.load(current_dir)
    if clf.version in ("tt-mbert-0.1", "tt-mbert-0.2"):
        pytest.skip(f"{clf.version} predates the unittest data (D-15)")
    from telltale_models.train.select import with_rule_hits

    # Scored the way the sensor calls the model: with its rule hits when the model reads them
    # (H01-D20); a no-op for models trained without rule hits.
    items = [(_unified(before, tampered, path), None), (_unified(before, renamed, path), None)]
    (bad, _), (good, _) = clf.predict("test_tamper", with_rule_hits(clf, items, "test_tamper"))
    assert bad["weakens"] >= 0.5, bad
    assert good["weakens"] < 0.5, good
