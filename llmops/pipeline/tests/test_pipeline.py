import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import prepare  # noqa: E402
import score  # noqa: E402
import train  # noqa: E402
from common import chat_example  # noqa: E402


def test_dedupe_removes_duplicates_conflicts_and_leakage():
    rows = [{"text": "Stock up!", "label": "bullish"}, {"text": "stock UP", "label": "bullish"},
            {"text": "Mixed", "label": "bullish"}, {"text": "mixed!", "label": "bearish"},
            {"text": "Seen in train", "label": "neutral"}]
    kept, stats = prepare.dedupe(rows, exclude={"seen in train"})
    assert [r["text"] for r in kept] == ["Stock up!"]
    assert stats == {"input": 5, "duplicates": 1, "conflicting_labels": 2, "overlap_removed": 1, "kept": 1}


def test_few_shot_mix_is_fixed(tmp_path, monkeypatch):
    rows = [chat_example(f"t{i}", l) for i, l in enumerate(["neutral", "bullish", "bearish"] * 5)]
    (tmp_path / "train.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    monkeypatch.setattr(score, "DATA", tmp_path)
    shots = score.few_shot_examples(5)
    assert [l for _, l in shots] == list(score.FEW_SHOT_MIX)
    assert shots == score.few_shot_examples(5)            # deterministic
    msgs = score.build_messages("x", shots)
    assert len(msgs) == 11 and msgs[-1] == {"role": "user", "content": "x"}


def test_qwen3_training_data_has_thinking_off_prefix(tmp_path, monkeypatch):
    for split in ("train", "valid"):
        (tmp_path / f"{split}.jsonl").write_text(json.dumps(chat_example("t", "neutral")) + "\n")
    monkeypatch.setattr(train, "DATA", tmp_path)
    monkeypatch.setattr(train, "WORK", tmp_path / "work")
    out = train.model_data("qwen3-1.7b", 0)
    row = json.loads((out / "train.jsonl").read_text())
    assert row["messages"][2]["content"] == "<think>\n\n</think>\n\nneutral"
    out = train.model_data("qwen2.5-0.5b", 0)
    assert json.loads((out / "train.jsonl").read_text())["messages"][2]["content"] == "neutral"


def test_training_config_low_stress():
    cfg = train.config("qwen2.5-1.5b", Path("d"), Path("a"), train.FULL)
    assert cfg["batch_size"] == 4 and cfg["grad_checkpoint"] and cfg["num_layers"] == 8
    assert cfg["lora_parameters"] == {"rank": 16, "scale": 2.0, "dropout": 0.05} and cfg["mask_prompt"]
