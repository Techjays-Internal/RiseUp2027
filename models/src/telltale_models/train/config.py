"""Training config (YAML) with the held-out guard (M05-T03-B2)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from ruamel.yaml import YAML

REPO_ROOT = Path(__file__).resolve().parents[4]


class HeldoutReferenced(ValueError):
    """The config points training or tuning at the held-out split."""


class LoraSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    r: int = 16
    alpha: int = 32
    dropout: float = 0.1
    target_modules: list[str] = Field(default_factory=lambda: ["Wqkv", "Wo", "Wi"])


class ExportSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_length: int = 2048
    opset: int = 17


class DataSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    train: dict[str, str]
    dev: dict[str, str]
    # H01 (additive): more training files per question, each repeated ``extra_weight`` times
    extra_train: dict[str, list[str]] = Field(default_factory=dict)
    extra_weight: int = Field(default=1, ge=1)


class TrainConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    base_model: str
    output_dir: str = "models/artifacts"
    data: DataSettings
    max_length: int = 512
    max_examples: int | None = None
    epochs: int = 3
    batch_size: int = 16
    lr: float = 3e-4
    head_lr: float = 1e-3
    weight_decay: float = 0.01
    warmup_ratio: float = 0.06
    label_smoothing: float = 0.05
    seed: int = 13
    device: str = "auto"
    gradient_checkpointing: bool = True
    lora: LoraSettings = Field(default_factory=LoraSettings)
    export: ExportSettings = Field(default_factory=ExportSettings)
    # H01 (additive, defaults keep M05 behaviour)
    rule_hits_input: bool = False  # a "rule hits: …" line in every input (D-19)
    full_finetune: bool = False  # train every encoder weight instead of a LoRA adapter
    full_lr: float = 3e-5

    def path(self, p: str) -> Path:
        q = Path(p)
        return q if q.is_absolute() else REPO_ROOT / q

    @property
    def run_dir(self) -> Path:
        return self.path(self.output_dir) / self.version


# H01 (D-19): evaluation-only data that a training config may never reference either
PROTECTED_PATHS = ("datasets/probes", "fixtures/otlp", "fixtures/scenarios", "evals/data")


def _mentions_heldout(value: Any) -> bool:
    if isinstance(value, str):
        v = value.lower().replace("-", "").replace("_", "")
        return "heldout" in v or any(p in value.replace("\\", "/") for p in PROTECTED_PATHS)
    if isinstance(value, dict):
        return any(_mentions_heldout(k) or _mentions_heldout(v) for k, v in value.items())
    if isinstance(value, list):
        return any(_mentions_heldout(v) for v in value)
    return False


def parse_config(raw: dict[str, Any]) -> TrainConfig:
    if _mentions_heldout(raw.get("data", {})):
        raise HeldoutReferenced(
            "training config references the held-out split (or probes, fixtures, scenarios, eval "
            "data); it is never trained or tuned on"
        )
    return TrainConfig.model_validate(raw)


def load_config(path: str | Path, overrides: dict[str, Any] | None = None) -> TrainConfig:
    raw = YAML(typ="safe").load(Path(path).read_text(encoding="utf-8")) or {}
    raw.update(overrides or {})
    return parse_config(raw)
