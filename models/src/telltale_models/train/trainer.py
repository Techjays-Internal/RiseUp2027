"""LoRA fine-tune of one shared encoder with a head per question, soft labels (M05-T03).

Batches are single-question (one head per step) and shuffled across questions. After each
epoch the dev set is scored; the best epoch (mean dev F1) is kept. Outputs in
``<output_dir>/<version>/``: ``adapter/`` (LoRA), ``heads.pt``, ``heads.json``,
``tokenizer.json``, ``train_config.json``, ``metrics.json``.
"""

from __future__ import annotations

import json
import math
import random
import shutil
import time
from pathlib import Path
from typing import Any

import structlog
import torch

from telltale_models.datasets.common import Example, read_jsonl
from telltale_models.encoding import Encoder
from telltale_models.questions import QUESTIONS
from telltale_models.train.config import TrainConfig
from telltale_models.train.metrics import question_metrics
from telltale_models.train.model import MultiHead, base_files, hidden_size, load_encoder, save_heads

log = structlog.get_logger("telltale.models.train")
PAD_MULTIPLE = 64


def _free_cache(device: torch.device) -> None:
    if device.type == "mps":
        torch.mps.empty_cache()
    elif device.type == "cuda":
        torch.cuda.empty_cache()


def pick_device(name: str) -> torch.device:
    if name != "auto":
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def target(ex: Example, smoothing: float) -> list[float]:
    labels = QUESTIONS[ex.question].labels
    if ex.soft:
        t = [float(ex.soft.get(lab, 0.0)) for lab in labels]
        s = sum(t) or 1.0
        t = [x / s for x in t]
    else:
        t = [1.0 if lab == ex.label else 0.0 for lab in labels]
    k = len(labels)
    return [(1 - smoothing) * x + smoothing / k for x in t]


def load_split(paths: dict[str, str], cfg: TrainConfig, cap: int | None) -> dict[str, list]:
    out: dict[str, list[Example]] = {}
    rng = random.Random(cfg.seed)
    for q, p in paths.items():
        items = read_jsonl(cfg.path(p))
        if cap:
            rng.shuffle(items)
            items = items[:cap]
        out[q] = items
    return out


def make_batches(
    data: dict[str, list[tuple[list[int], list[float]]]], batch_size: int, rng: random.Random
) -> list[tuple[str, list[tuple[list[int], list[float]]]]]:
    """Length-bucketed batches (less padding), shuffled within buckets and in batch order."""
    batches = []
    for q, items in data.items():
        items = items[:]
        rng.shuffle(items)
        bucket = batch_size * 8
        for b in range(0, len(items), bucket):
            chunk = sorted(items[b : b + bucket], key=lambda r: len(r[0]))
            batches += [(q, chunk[i : i + batch_size]) for i in range(0, len(chunk), batch_size)]
    rng.shuffle(batches)
    return batches


def collate(
    rows: list[list[int]], pad_id: int, device: torch.device
) -> tuple[torch.Tensor, torch.Tensor]:
    width = max(len(r) for r in rows)
    width = -(-width // PAD_MULTIPLE) * PAD_MULTIPLE  # few distinct shapes (MPS allocator cache)
    ids = torch.full((len(rows), width), pad_id, dtype=torch.long)
    mask = torch.zeros((len(rows), width), dtype=torch.long)
    for i, r in enumerate(rows):
        ids[i, : len(r)] = torch.tensor(r)
        mask[i, : len(r)] = 1
    return ids.to(device), mask.to(device)


@torch.no_grad()
def predict(
    model: MultiHead,
    encoder: Encoder,
    question: str,
    examples: list[Example],
    device: torch.device,
    batch_size: int = 32,
) -> list[dict[str, float]]:
    model.eval()
    labels = QUESTIONS[question].labels
    ids = [encoder.encode(question, ex.text, ex.extra)[0] for ex in examples]
    order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
    out: list[dict[str, float] | None] = [None] * len(ids)
    for s in range(0, len(order), batch_size):
        idx = order[s : s + batch_size]
        x, m = collate([ids[i] for i in idx], encoder.pad_id, device)
        probs = torch.softmax(model(x, m, question).float(), dim=-1).cpu().tolist()
        for i, p in zip(idx, probs, strict=True):
            out[i] = dict(zip(labels, p, strict=True))
    return out  # type: ignore[return-value]


def evaluate(
    model: MultiHead, encoder: Encoder, dev: dict[str, list[Example]], device: torch.device
) -> dict[str, Any]:
    return {
        q: question_metrics(q, [ex.label for ex in exs], predict(model, encoder, q, exs, device))
        for q, exs in dev.items()
    }


def train(cfg: TrainConfig) -> Path:
    from peft import LoraConfig, get_peft_model

    t_start = time.time()
    torch.manual_seed(cfg.seed)
    rng = random.Random(cfg.seed)
    device = pick_device(cfg.device)
    run_dir = cfg.run_dir
    run_dir.mkdir(parents=True, exist_ok=True)
    _enc_dir, tok_path, _ = base_files(cfg.path(cfg.base_model))
    enc = Encoder.from_file(tok_path, cfg.max_length, rule_hits=cfg.rule_hits_input)

    train_raw = load_split(cfg.data.train, cfg, cfg.max_examples)
    for q, paths in cfg.data.extra_train.items():  # H01 realistic data, upweighted
        for p in paths:
            train_raw.setdefault(q, []).extend(read_jsonl(cfg.path(p)) * cfg.data.extra_weight)
    dev = load_split(cfg.data.dev, cfg, cfg.max_examples)
    train_data = {
        q: [(enc.encode(q, ex.text, ex.extra)[0], target(ex, cfg.label_smoothing)) for ex in exs]
        for q, exs in train_raw.items()
    }

    encoder = load_encoder(cfg.path(cfg.base_model))
    if cfg.gradient_checkpointing and hasattr(encoder, "gradient_checkpointing_enable"):
        encoder.gradient_checkpointing_enable(
            gradient_checkpointing_kwargs={"use_reentrant": False}
        )
    if not cfg.full_finetune:
        lora = LoraConfig(
            r=cfg.lora.r,
            lora_alpha=cfg.lora.alpha,
            lora_dropout=cfg.lora.dropout,
            target_modules=cfg.lora.target_modules,
        )
        encoder = get_peft_model(encoder, lora)
    model = MultiHead(encoder, hidden_size(encoder)).to(device)

    lora_params = [p for n, p in model.named_parameters() if p.requires_grad and "heads" not in n]
    head_params = list(model.heads.parameters())
    opt = torch.optim.AdamW(
        [
            {"params": lora_params, "lr": cfg.full_lr if cfg.full_finetune else cfg.lr},
            {"params": head_params, "lr": cfg.head_lr},
        ],
        weight_decay=cfg.weight_decay,
    )
    steps_per_epoch = sum(math.ceil(len(v) / cfg.batch_size) for v in train_data.values())
    total = max(steps_per_epoch * cfg.epochs, 1)
    warmup = int(total * cfg.warmup_ratio)

    def lr_lambda(step: int) -> float:
        if step < warmup:
            return (step + 1) / max(warmup, 1)
        return max(0.0, (total - step) / max(total - warmup, 1))

    sched = torch.optim.lr_scheduler.LambdaLR(opt, lr_lambda)
    best: dict[str, Any] | None = None
    history = []
    step = 0
    for epoch in range(cfg.epochs):
        model.train()
        t0 = time.time()
        running = 0.0
        for q, rows in make_batches(train_data, cfg.batch_size, rng):
            x, m = collate([r[0] for r in rows], enc.pad_id, device)
            y = torch.tensor([r[1] for r in rows], dtype=torch.float32, device=device)
            logits = model(x, m, q)
            loss = -(y * torch.log_softmax(logits.float(), dim=-1)).sum(-1).mean()
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            running += loss.item()
            step += 1
            if step % 25 == 0:
                _free_cache(device)
            if step % 50 == 0:
                log.info(
                    "train_step",
                    step=step,
                    total=total,
                    loss=round(running / 50, 4),
                    s_per_step=round((time.time() - t0) / (step - epoch * steps_per_epoch), 3),
                )
                running = 0.0
        _free_cache(device)
        dev_metrics = evaluate(model, enc, dev, device)
        _free_cache(device)
        mean_f1 = sum(v["f1"] for v in dev_metrics.values()) / max(len(dev_metrics), 1)
        history.append(
            {"epoch": epoch + 1, "mean_f1": round(mean_f1, 4), "seconds": round(time.time() - t0)}
        )
        log.info("epoch_done", **history[-1])
        if best is None or mean_f1 > best["mean_f1"]:
            best = {"epoch": epoch + 1, "mean_f1": mean_f1, "questions": dev_metrics}
            if cfg.full_finetune:  # whole encoder (H01); export loads it instead of an adapter
                model.encoder.save_pretrained(str(run_dir / "encoder"))
            else:
                model.encoder.save_pretrained(str(run_dir / "adapter"))
            save_heads(model, run_dir)

    assert best is not None
    shutil.copy2(tok_path, run_dir / "tokenizer.json")
    (run_dir / "train_config.json").write_text(cfg.model_dump_json(indent=2) + "\n")
    metrics = {
        "version": cfg.version,
        "base_model": cfg.base_model,
        "split": "dev",
        "best_epoch": best["epoch"],
        "questions": best["questions"],
        "history": history,
        "device": str(device),
        "train_examples": {q: len(v) for q, v in train_data.items()},
        "train_seconds": round(time.time() - t_start),
    }
    write_metrics(run_dir / "metrics.json", metrics)
    return run_dir


def write_metrics(path: Path, metrics: dict[str, Any]) -> None:
    path.write_text(json.dumps(metrics, indent=2) + "\n")
