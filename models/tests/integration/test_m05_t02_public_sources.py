"""M05-T02 with the public datasets (network on first run; cached by huggingface_hub)."""

from __future__ import annotations

import pytest

from telltale_models.datasets import build

pytestmark = pytest.mark.integration


def test_M05_T02_G1_injection_with_public_sources_balanced(tmp_path):
    pytest.importorskip("pyarrow")
    manifest = build.build(
        tmp_path / "b", seed=13, sizes={"injection": 400}, public=True, questions=("injection",)
    )
    entry = manifest["questions"]["injection"]
    assert entry["labels"] == {"clean": 400, "injection": 400}
    assert {"deepset-prompt-injections", "lakera-gandalf-ignore"} <= set(entry["sources"])
