"""Shared fixtures for M05 tests.

Tests that need downloaded models or a trained artifact skip with a clear reason when the
files are absent (run ``uv run python -m telltale_models.fetch`` and the training pipeline
first). Torch-based tests need the ``train`` extra.
"""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

MODELS_DIR = Path(__file__).resolve().parents[1]
ARTIFACTS = Path(os.environ.get("TELLTALE_M05_ARTIFACTS", MODELS_DIR / "artifacts"))
BASE_MODEL = ARTIFACTS / "hf" / "modernbert-base"
INTERIM = ARTIFACTS / "interim" / "protectai-deberta-v3-injection-v2"
CURRENT = ARTIFACTS / "current"


def _need(path: Path, what: str) -> Path:
    if not path.exists():
        pytest.skip(f"{what} not present at {path} (see models/README.md)")
    return path


@pytest.fixture
def base_model_dir() -> Path:
    return _need(BASE_MODEL / "model.safetensors", "base model").parent


@pytest.fixture
def interim_dir() -> Path:
    return _need(INTERIM / "meta.json", "interim classifier").parent


@pytest.fixture
def current_dir() -> Path:
    return _need(CURRENT / "meta.json", "promoted Telltale model").parent


@pytest.fixture
def torch_available() -> None:
    if importlib.util.find_spec("torch") is None:
        pytest.skip("needs the train extra (torch)")


def build_tiny_base(path: Path) -> Path:
    """A tiny random ModernBERT + word-level tokenizer (no download), for smoke tests."""
    from tokenizers import Tokenizer, models, pre_tokenizers, processors, trainers
    from transformers import ModernBertConfig, ModernBertModel

    from telltale_models.datasets import admission, injection, tamper

    texts = [ex.text for ex in injection.generate(40, 1) + admission.generate(20, 1)]
    texts += [ex.text for ex in tamper.generate(1, 1, per_op=1)]
    texts += ["injection: test_tamper: admission: user: action: assistant:"]
    tok = Tokenizer(models.WordLevel(unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    specials = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]"]
    tok.train_from_iterator(
        texts, trainers.WordLevelTrainer(vocab_size=3000, special_tokens=specials)
    )
    tok.post_processor = processors.TemplateProcessing(
        single="[CLS] $A [SEP]", special_tokens=[("[CLS]", 2), ("[SEP]", 3)]
    )
    path.mkdir(parents=True, exist_ok=True)
    tok.save(str(path / "tokenizer.json"))
    config = ModernBertConfig(
        vocab_size=tok.get_vocab_size(),
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=2,
        max_position_embeddings=2048,
        pad_token_id=0,
        cls_token_id=2,
        sep_token_id=3,
        bos_token_id=2,
        eos_token_id=3,
        global_attn_every_n_layers=1,
        local_attention=64,
    )
    ModernBertModel(config).save_pretrained(str(path))
    return path


def write_tiny_data(root: Path, counts: dict[str, int], split: str, seed: int) -> dict[str, str]:
    from telltale_models.datasets import admission, injection, tamper
    from telltale_models.datasets.common import write_jsonl

    gens = {
        "injection": lambda n: injection.generate(n, seed),
        "test_tamper": lambda n: tamper.generate(1, seed, per_op=2),
        "admission": lambda n: admission.generate(n, seed),
    }
    paths = {}
    for q, n in counts.items():
        exs = gens[q](n)[:n]
        p = root / q / f"{split}.jsonl"
        write_jsonl(p, exs)
        paths[q] = str(p)
    return paths


@pytest.fixture(scope="session")
def tiny_run(tmp_path_factory) -> Path:
    """Tiny training run: 100 examples, CPU, 1 epoch (M05-T03-G1). Returns the run dir."""
    if importlib.util.find_spec("torch") is None:
        pytest.skip("needs the train extra (torch)")
    from telltale_models.train.config import parse_config
    from telltale_models.train.trainer import train

    root = tmp_path_factory.mktemp("tiny")
    base = build_tiny_base(root / "base")
    train_paths = write_tiny_data(
        root / "data", {"injection": 34, "test_tamper": 33, "admission": 33}, "train", 1
    )
    dev_paths = write_tiny_data(
        root / "data", {"injection": 20, "test_tamper": 20, "admission": 20}, "dev", 2
    )
    cfg = parse_config(
        {
            "version": "tiny-0.0",
            "base_model": str(base),
            "output_dir": str(root / "artifacts"),
            "data": {"train": train_paths, "dev": dev_paths},
            "max_length": 128,
            "epochs": 1,
            "batch_size": 8,
            "device": "cpu",
            "export": {"max_length": 256, "opset": 17},
        }
    )
    return train(cfg)
