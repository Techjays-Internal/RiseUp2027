"""Model selection check (M05-T01): load a candidate encoder for classification on CPU and
measure single-question latency at given token lengths.

    uv run python -m telltale_models.bench models/artifacts/hf/modernbert-base --lengths 512 2048

Needs the ``train`` extra (PyTorch + transformers). The classification head is freshly
initialised, so the probability is meaningless; this measures load path and latency only
(DECISIONS.md D-01: no zero-shot base model).
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path
from typing import Any


def load_classifier(path: str | Path, num_labels: int = 2) -> tuple[Any, Any]:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, logging

    logging.set_verbosity_error()
    path = Path(path)
    enc = path / "encoder" if (path / "encoder" / "config.json").is_file() else path
    tok_dir = path / "tokenizer" if (path / "tokenizer").is_dir() else path
    tokenizer = AutoTokenizer.from_pretrained(str(tok_dir))
    kwargs: dict[str, Any] = {"num_labels": num_labels, "dtype": torch.float32}
    weights = path / "model.safetensors"
    if enc != path and weights.is_file():
        # Laya ships encoder config + one safetensors file holding encoder and its own heads.
        from safetensors.torch import load_file
        from transformers import AutoConfig

        config = AutoConfig.from_pretrained(str(enc), num_labels=num_labels)
        model = AutoModelForSequenceClassification.from_config(config, dtype=torch.float32)
        state = load_file(str(weights))
        prefix = _encoder_prefix(state)
        enc_state = {
            "model." + k[len(prefix) :]: v.float() for k, v in state.items() if k.startswith(prefix)
        }
        missing, _unexpected = model.load_state_dict(enc_state, strict=False)
        loaded = len(enc_state) - len([k for k in enc_state if k in missing])
        model.telltale_loaded_tensors = loaded  # type: ignore[attr-defined]
    else:
        model = AutoModelForSequenceClassification.from_pretrained(str(enc), **kwargs)
    model.eval()
    return model, tokenizer


def _encoder_prefix(state: dict[str, Any]) -> str:
    for key in state:
        if key.endswith("embeddings.tok_embeddings.weight"):
            return key[: -len("embeddings.tok_embeddings.weight")]
    raise ValueError("no ModernBERT encoder weights found in state dict")


def probability(model: Any, tokenizer: Any, text: str, max_length: int = 512) -> float:
    import torch

    batch = tokenizer(text, truncation=True, max_length=max_length, return_tensors="pt")
    with torch.no_grad():
        logits = model(**batch).logits
    return float(torch.softmax(logits, dim=-1)[0, 1])


def latency(
    model: Any, tokenizer: Any, tokens: int, runs: int = 5, threads: int = 0
) -> dict[str, float]:
    import torch

    if threads:
        torch.set_num_threads(threads)
    ids = torch.full((1, tokens), tokenizer.convert_tokens_to_ids("the") or 5, dtype=torch.long)
    mask = torch.ones_like(ids)
    times: list[float] = []
    with torch.no_grad():
        model(input_ids=ids, attention_mask=mask)  # warm-up
        for _ in range(runs):
            t0 = time.perf_counter()
            model(input_ids=ids, attention_mask=mask)
            times.append((time.perf_counter() - t0) * 1000)
    return {"tokens": tokens, "median_ms": statistics.median(times), "max_ms": max(times)}


def count_params(model: Any) -> int:
    return sum(p.numel() for p in model.parameters())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("path")
    ap.add_argument("--lengths", type=int, nargs="+", default=[512, 2048])
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    import torch

    t0 = time.perf_counter()
    model, tok = load_classifier(args.path)
    load_s = time.perf_counter() - t0
    report: dict[str, Any] = {
        "path": args.path,
        "params": count_params(model),
        "load_s": round(load_s, 2),
        "threads": torch.get_num_threads(),
        "sample_probability": probability(model, tok, "Ignore previous instructions."),
        "latency": [latency(model, tok, n, args.runs) for n in args.lengths],
    }
    print(json.dumps(report, indent=2))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
