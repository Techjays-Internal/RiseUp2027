"""LoRA fine-tune on an NVIDIA GPU (Cloud Run job, L4), the GPU twin of finetune/train.py (MLX).

Same model revision, same cleaned data (train.jsonl / valid.jsonl from finetune/prepare.py),
same settings from finetune/config.yaml:
  LoRA rank 8, scale 20 (lora_alpha = 160), all 7 linear layers of the top 16 of 28 blocks
  (5.28 M trainable, as MLX reported), AdamW lr 1e-4, 50 warm-up steps then cosine decay,
  batch 8, 1,200 steps, loss on the answer only, seed 42, max 256 tokens, bf16.

Reads and writes the bucket mounted at $WORK:
  in   data/train.jsonl, data/valid.jsonl, config.yaml
  out  models/<name>/  (merged model, safetensors) and runs/<name>/{train.log,loss.csv,run.json}
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import time
from pathlib import Path

import torch
import yaml
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

WORK = Path(os.environ.get("WORK", "/work"))
NAME = os.environ.get("RUN_NAME", "bos-finsent-ft-gpu-v1")
cfg = yaml.safe_load((WORK / "config.yaml").read_text())
t = cfg["train"]
OUT_MODEL, OUT_RUN = WORK / "models" / NAME, WORK / "runs" / NAME
OUT_RUN.mkdir(parents=True, exist_ok=True)
log_f = open(OUT_RUN / "train.log", "w")


def log(msg: str) -> None:
    line = f"{time.strftime('%H:%M:%S')} {msg}"
    print(line, flush=True)
    log_f.write(line + "\n")
    log_f.flush()


random.seed(cfg["seed"])
torch.manual_seed(cfg["seed"])
assert torch.cuda.is_available(), "no GPU"
gpu = torch.cuda.get_device_name(0)
log(f"GPU {gpu}; torch {torch.__version__}")

started = time.time()
tok = AutoTokenizer.from_pretrained(cfg["model"]["repo"], revision=cfg["model"]["revision"])
model = AutoModelForCausalLM.from_pretrained(cfg["model"]["repo"], revision=cfg["model"]["revision"],
                                             dtype=torch.bfloat16).cuda()
n_layers = model.config.num_hidden_layers
lora = LoraConfig(r=t["lora_rank"], lora_alpha=t["lora_scale"] * t["lora_rank"], lora_dropout=t["lora_dropout"],
                  target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                  layers_to_transform=list(range(n_layers - t["num_layers"], n_layers)), task_type="CAUSAL_LM")
model = get_peft_model(model, lora)
trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
log(f"trainable parameters: {trainable / 1e6:.3f} M (MLX run: 5.276 M)")


def encode(row: dict) -> tuple[list[int], list[int]]:
    msgs = row["messages"]
    prompt = tok.apply_chat_template(msgs[:-1], add_generation_prompt=True, tokenize=True)
    full = tok.apply_chat_template(msgs, tokenize=True)
    if hasattr(prompt, "input_ids"):
        prompt, full = prompt["input_ids"], full["input_ids"]
    full = full[: t["max_seq_length"]]
    labels = [-100] * len(prompt) + full[len(prompt):]          # loss on the answer only
    return full, labels[: len(full)]


def load(name: str) -> list[tuple[list[int], list[int]]]:
    return [encode(json.loads(line)) for line in (WORK / "data" / name).read_text().splitlines() if line.strip()]


train, valid = load("train.jsonl"), load("valid.jsonl")
log(f"train {len(train)} rows, valid {len(valid)} rows")


def batches(rows: list, size: int, shuffle: bool):
    while True:
        order = list(range(len(rows)))
        if shuffle:
            random.shuffle(order)
        for i in range(0, len(order) - size + 1, size):
            yield [rows[j] for j in order[i:i + size]]
        if not shuffle:
            return


def collate(batch: list) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    width = max(len(x) for x, _ in batch)
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    ids = torch.tensor([x + [pad] * (width - len(x)) for x, _ in batch])
    lab = torch.tensor([y + [-100] * (width - len(y)) for _, y in batch])
    att = torch.tensor([[1] * len(x) + [0] * (width - len(x)) for x, _ in batch])
    return ids.cuda(), lab.cuda(), att.cuda()


@torch.no_grad()
def val_loss() -> float:
    model.eval()
    losses = []
    for k, b in enumerate(batches(valid, t["batch_size"], shuffle=False)):
        if k >= t["val_batches"]:
            break
        ids, lab, att = collate(b)
        losses.append(model(input_ids=ids, attention_mask=att, labels=lab).loss.item())
    model.train()
    return sum(losses) / len(losses)


opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=t["learning_rate"], weight_decay=0.0)
iters, warm, lr_max, lr_min = t["iters"], t["warmup"], t["learning_rate"], 1e-6


def lr_at(step: int) -> float:                                  # as finetune/train.py's MLX schedule
    if step < warm:
        return 1e-7 + (lr_max - 1e-7) * step / warm
    p = (step - warm) / max(1, iters - warm)
    return lr_min + 0.5 * (lr_max - lr_min) * (1 + math.cos(math.pi * p))


curve = ["step,split,loss"]
v = val_loss()
log(f"step 0 val {v:.3f}")
curve.append(f"0,validation,{v:.4f}")
model.train()
stream, running = batches(train, t["batch_size"], shuffle=True), []
t_train = time.time()
for step in range(1, iters + 1):
    for g in opt.param_groups:
        g["lr"] = lr_at(step)
    ids, lab, att = collate(next(stream))
    loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
    loss.backward()
    opt.step()
    opt.zero_grad(set_to_none=True)
    running.append(loss.item())
    if step % 20 == 0:
        curve.append(f"{step},train,{sum(running) / len(running):.4f}")
        log(f"step {step} train {sum(running) / len(running):.3f} lr {lr_at(step):.2e}")
        running = []
    if step % t["steps_per_eval"] == 0:
        v = val_loss()
        curve.append(f"{step},validation,{v:.4f}")
        log(f"step {step} val {v:.3f}")
train_seconds = time.time() - t_train
log(f"training: {train_seconds / 60:.1f} min for {iters} steps")

merged = model.merge_and_unload()
OUT_MODEL.mkdir(parents=True, exist_ok=True)
merged.save_pretrained(OUT_MODEL, safe_serialization=True)
tok.save_pretrained(OUT_MODEL)
digest = hashlib.sha256()
for f in sorted(OUT_MODEL.glob("*.safetensors")):
    digest.update(f.read_bytes())
(OUT_RUN / "loss.csv").write_text("\n".join(curve) + "\n")
run = {"name": NAME, "gpu": gpu, "torch": torch.__version__,
       "packages": {p: __import__(p).__version__ for p in ("transformers", "peft", "accelerate")},
       "trainable_params": trainable, "train_rows": len(train), "valid_rows": len(valid),
       "train_minutes": round(train_seconds / 60, 2), "total_minutes": round((time.time() - started) / 60, 2),
       "final_val_loss": v, "weights_sha256": digest.hexdigest(), "settings": t,
       "base_model": cfg["model"], "dataset": cfg["dataset"]}
(OUT_RUN / "run.json").write_text(json.dumps(run, indent=2) + "\n")
log(f"saved {OUT_MODEL} sha256 {digest.hexdigest()[:12]}; total {run['total_minutes']} min")
