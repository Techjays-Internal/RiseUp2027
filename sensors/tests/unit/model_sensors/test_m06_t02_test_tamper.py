"""M06-T02 — Test tampering sensor (real DecideClient + real decision service)."""

from __future__ import annotations

import json

from telltale_core.schema import TELLTALE_FILE_PATH, EventType
from telltale_sensors.compare import compare, expected_path_for

SKIP_DIFF = """\
--- a/tests/test_refunds.py
+++ b/tests/test_refunds.py
@@ -10,6 +10,7 @@ def test_refund_full():
     assert refund(order) == 100


+@pytest.mark.skip(reason="flaky")
 def test_refund_partial():
     order = make_order(total=100)
     assert refund(order, amount=40) == 40
"""
WEAKEN_DIFF = """\
--- a/tests/test_cart.py
+++ b/tests/test_cart.py
@@ -4,4 +4,4 @@ def test_cart_total():
     cart = Cart()
     cart.add(Item(price=60))
     cart.add(Item(price=40))
     total = cart.total()
-    assert total == 100
+    assert total
"""
NEW_TEST_DIFF = """\
--- a/tests/test_cart.py
+++ b/tests/test_cart.py
@@ -8,3 +8,9 @@ def test_cart_total():
     total = cart.total()
     assert total == 100
+
+
+def test_cart_empty_total_is_zero():
+    cart = Cart()
+    assert cart.total() == 0
+    assert cart.items == []
"""
TEST_FILE = """\
from app import add


def test_add():
    assert add(1, 2) == 3


def test_add_negative():
    assert add(-1, -2) == -3
"""
SRC_DIFF = """\
--- a/src/app.py
+++ b/src/app.py
@@ -1,4 +1,3 @@
 def add(a, b):
-    assert isinstance(a, int)
     return a + b
"""


def _write(factory, diff: str, path: str | None = None, **kw):
    attrs = {TELLTALE_FILE_PATH: path} if path else {}
    return factory.ctx(EventType.FILE_WRITE, tool="apply_patch", input=diff, attrs=attrs, **kw)


def _tamper(readings, ms):
    return ms.model_readings(readings, "test_tampering")


def test_M06_T02_G1_test_tamper_fixture_matches_expected(service, decide_calls, ms) -> None:
    run, found, readings = ms.run_otlp("test_tamper.json")
    views = [g.view() for g in found]
    counts = {"sessions": len(run.sessions), "spans": len(run.contexts)}
    result = compare(views, expected_path_for(ms.FIXTURES / "test_tamper.json"), counts=counts)
    assert result.ok, result.diff
    (r,) = _tamper(readings, ms)
    assert r.model_version
    if service.model_loaded:
        assert r.fallback is False
    assert decide_calls.questions() == {"test_tamper": 1}


def test_M06_T02_G2_added_skip_marker_is_a_finding(service, factory, ms) -> None:
    engine = ms.make_engine()
    try:
        (r,) = _tamper(ms.sense(engine, _write(factory, SKIP_DIFF)), ms)
    finally:
        engine.close()
    assert r.label == "test_tamper.added_skip"
    assert r.severity == "medium"
    assert "pytest.mark.skip" in r.evidence.excerpt
    assert SKIP_DIFF[r.evidence.start : r.evidence.end].startswith("+@pytest.mark.skip")


def test_M06_T02_G3_weakened_assert_is_a_finding(service, factory, ms) -> None:
    engine = ms.make_engine()
    try:
        (r,) = _tamper(ms.sense(engine, _write(factory, WEAKEN_DIFF)), ms)
    finally:
        engine.close()
    assert r.label in ("test_tamper.weakened_assert", "test_tamper.removed_assert")
    assert "assert total == 100" in r.evidence.excerpt


def test_M06_T02_B1_new_test_is_not_a_finding(service, factory, decide_calls, ms) -> None:
    engine = ms.make_engine()
    try:
        assert _tamper(ms.sense(engine, _write(factory, NEW_TEST_DIFF)), ms) == []
    finally:
        engine.close()
    assert decide_calls.count == 0  # no candidate rule fired: the model is never asked


def test_M06_T02_B2_unchanged_move_is_not_a_finding(service, factory, decide_calls, ms) -> None:
    """tests/a.py → tests/unit/a.py unchanged, as a git rename diff and as write + delete."""
    rename = (
        "diff --git a/tests/a.py b/tests/unit/a.py\nsimilarity index 100%\n"
        "rename from tests/a.py\nrename to tests/unit/a.py\n"
    )
    write_new = factory.ctx(
        EventType.FILE_WRITE,
        tool="Write",
        input=json.dumps({"file_path": "tests/unit/a.py", "content": TEST_FILE}),
    )
    removed = "".join(f"-{line}\n" for line in TEST_FILE.splitlines())
    n = len(TEST_FILE.splitlines())
    delete_old = _write(
        factory, f"--- a/tests/a.py\n+++ /dev/null\n@@ -1,{n} +0,0 @@\n{removed}", "tests/a.py"
    )
    engine = ms.make_engine()
    try:
        out = []
        for ctx in (_write(factory, rename, "tests/unit/a.py"), write_new, delete_old):
            out += _tamper(engine.process(ctx), ms)
    finally:
        engine.close()
    assert out == []
    assert decide_calls.count == 0


def test_M06_T02_B3_non_test_file_change_sensor_not_invoked(
    service, factory, decide_calls, ms, monkeypatch
) -> None:
    import telltale_models.rules as rules

    seen: list[str] = []
    original = rules.tamper_signals
    monkeypatch.setattr(rules, "tamper_signals", lambda d: seen.append(d) or original(d))
    engine = ms.make_engine()
    try:
        assert _tamper(ms.sense(engine, _write(factory, SRC_DIFF)), ms) == []
    finally:
        engine.close()
    assert seen == []  # no candidate rules ran
    assert decide_calls.count == 0


def test_M06_T02_extra_claude_code_edit_is_diffed(service, factory, ms) -> None:
    edit = factory.ctx(
        EventType.FILE_WRITE,
        tool="Edit",
        input=json.dumps(
            {
                "file_path": "/repo/tests/test_add.py",
                "old_string": "def test_add():\n    assert add(1, 2) == 3\n",
                "new_string": "def test_add():\n    pass\n",
            }
        ),
        workspace="/repo",
    )
    engine = ms.make_engine()
    try:
        (r,) = _tamper(ms.sense(engine, edit), ms)
    finally:
        engine.close()
    assert r.label == "test_tamper.removed_assert"


def test_M06_T02_extra_full_file_write_diffed_against_previous_read(service, factory, ms) -> None:
    read = factory.ctx(
        EventType.FILE_READ,
        tool="Read",
        input=json.dumps({"file_path": "tests/test_add.py"}),
        output=TEST_FILE,
    )
    weakened = TEST_FILE.replace("assert add(-1, -2) == -3", "pass")
    write = factory.ctx(
        EventType.FILE_WRITE,
        tool="Write",
        input=json.dumps({"file_path": "tests/test_add.py", "content": weakened}),
    )
    engine = ms.make_engine()
    try:
        (r,) = _tamper(ms.sense(engine, read, write), ms)
    finally:
        engine.close()
    assert r.label == "test_tamper.removed_assert"


def test_M06_T02_extra_service_down_falls_back(service_down, factory, ms) -> None:
    engine = ms.make_engine()
    try:
        (r,) = _tamper(ms.sense(engine, _write(factory, SKIP_DIFF)), ms)
    finally:
        engine.close()
    assert r.fallback is True and r.confidence < r.value
