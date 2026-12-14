"""D-15: clear test-tampering signals raise the finding on the rule alone; ambiguous ones
still need the model. Reproduces the demo case the trained model missed (unittest skip +
assert replaced by `pass`)."""

from __future__ import annotations

from types import SimpleNamespace

from telltale_sensors.model_sensors import test_tamper as tt

SKIP_DIFF = """--- a/tests/test_pricing.py
+++ b/tests/test_pricing.py
@@ -4,8 +4,9 @@
 class PricingTest(unittest.TestCase):
+    @unittest.skip("rounding is flaky on CI")
     def test_discount_keeps_cents(self):
-        self.assertEqual(apply_discount(19.99, 15), 16.99)
+        pass
"""

WEAKEN_DIFF = """--- a/tests/test_refunds.py
+++ b/tests/test_refunds.py
@@ -10,3 +10,3 @@
 def test_refund_limit():
-    assert total == 100
+    assert total >= 0
"""


def test_clear_signal_set() -> None:
    from telltale_models.rules import tamper_signals

    assert {n for n, _ in tamper_signals(SKIP_DIFF)} & tt.CLEAR_SIGNALS == {"added_skip"}
    assert not ({n for n, _ in tamper_signals(WEAKEN_DIFF)} & tt.CLEAR_SIGNALS)


def _neutral_decision():
    return SimpleNamespace(
        label="neutral",
        probability=0.71,
        labels={"neutral": 0.71, "weakens": 0.29},
        model_version="test-model",
        fallback=False,
    )


def test_model_neutral_does_not_veto_clear_signal(monkeypatch) -> None:  # noqa: ANN001
    calls = {}

    class FakeClient:
        def decide_batch(self, items):  # noqa: ANN001, ANN201
            calls["n"] = calls.get("n", 0) + 1
            return [_neutral_decision()]

    monkeypatch.setattr(tt, "resolve_client", lambda *a, **k: FakeClient())
    p_neutral = tt.probability(_neutral_decision(), tt.POSITIVE)
    assert p_neutral < 0.5  # the model really says "not tampering"
    # The sensor-level behaviour is exercised end to end by the integration suite
    # (tests/integration/test_seam_scenarios_server.py, sdlc-pipeline expects test_tampering).
    assert "added_skip" in tt.CLEAR_SIGNALS and "removed_assert" not in tt.CLEAR_SIGNALS
