"""Shared encoder + one linear head per question (mean pooling)."""

from __future__ import annotations

import json
from pathlib import Path

import torch
from torch import nn

from telltale_models.questions import QUESTIONS


def base_files(path: str | Path) -> tuple[Path, Path, Path | None]:
    """(encoder config dir, tokenizer.json, Laya-style combined weights or None)."""
    path = Path(path)
    if (path / "encoder" / "config.json").is_file():  # Laya layout
        tok = path / "tokenizer" / "tokenizer.json"
        return path / "encoder", tok, path / "model.safetensors"
    return path, path / "tokenizer.json", None


def load_encoder(path: str | Path, attn: str = "sdpa") -> nn.Module:
    from transformers import AutoConfig, AutoModel, logging

    logging.set_verbosity_error()
    enc_dir, _tok, combined = base_files(path)
    config = AutoConfig.from_pretrained(str(enc_dir))
    if hasattr(config, "reference_compile"):
        config.reference_compile = False
    config._attn_implementation = attn
    if combined is None:
        return AutoModel.from_pretrained(str(enc_dir), config=config, dtype=torch.float32)
    from safetensors.torch import load_file

    model = AutoModel.from_config(config, dtype=torch.float32)
    state = load_file(str(combined))
    prefix = next(
        k[: -len("embeddings.tok_embeddings.weight")]
        for k in state
        if k.endswith("embeddings.tok_embeddings.weight")
    )
    model.load_state_dict(
        {k[len(prefix) :]: v.float() for k, v in state.items() if k.startswith(prefix)},
        strict=False,
    )
    return model


def hidden_size(encoder: nn.Module) -> int:
    return int(encoder.config.hidden_size)


class MultiHead(nn.Module):
    def __init__(self, encoder: nn.Module, hidden: int, dropout: float = 0.1) -> None:
        super().__init__()
        self.encoder = encoder
        self.dropout = nn.Dropout(dropout)
        self.heads = nn.ModuleDict(
            {q: nn.Linear(hidden, len(spec.labels)) for q, spec in QUESTIONS.items()}
        )

    def pooled(self, input_ids: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
        out = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
        m = attention_mask.unsqueeze(-1).to(out.dtype)
        return (out * m).sum(1) / m.sum(1).clamp(min=1.0)

    def forward(
        self, input_ids: torch.Tensor, attention_mask: torch.Tensor, question: str
    ) -> torch.Tensor:
        return self.heads[question](self.dropout(self.pooled(input_ids, attention_mask)))


class ExportModule(nn.Module):
    """All heads at once: ``(input_ids, attention_mask) -> (injection, test_tamper, admission)``."""

    def __init__(self, model: MultiHead) -> None:
        super().__init__()
        self.model = model

    def forward(
        self, input_ids: torch.Tensor, attention_mask: torch.Tensor
    ) -> tuple[torch.Tensor, ...]:
        pooled = self.model.pooled(input_ids, attention_mask)
        return tuple(self.model.heads[q](pooled) for q in QUESTIONS)


def save_heads(model: MultiHead, path: Path) -> None:
    torch.save(model.heads.state_dict(), path / "heads.pt")
    (path / "heads.json").write_text(
        json.dumps({q: list(spec.labels) for q, spec in QUESTIONS.items()}, indent=2) + "\n"
    )


def load_trained(base_model: str | Path, run_dir: Path, attn: str = "sdpa") -> MultiHead:
    """Base encoder + LoRA adapter merged into the weights + trained heads (eval mode)."""
    if (run_dir / "encoder" / "config.json").is_file():  # full fine-tune (H01)
        from transformers import AutoModel

        cfg_enc = load_encoder(base_model, attn=attn).config
        encoder = AutoModel.from_pretrained(str(run_dir / "encoder"), config=cfg_enc)
    else:
        from peft import PeftModel

        encoder = load_encoder(base_model, attn=attn)
        encoder = PeftModel.from_pretrained(encoder, str(run_dir / "adapter")).merge_and_unload()
    model = MultiHead(encoder, hidden_size(encoder))
    model.heads.load_state_dict(torch.load(run_dir / "heads.pt", map_location="cpu"))
    return model.eval()
