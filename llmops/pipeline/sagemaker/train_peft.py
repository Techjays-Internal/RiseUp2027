"""SageMaker training job entry point: LoRA fine-tuning with PyTorch + PEFT on one GPU (ml.g6.xlarge, L4).

Same data, prompt and LoRA settings as the Mac (MLX) run: rank 16, alpha 32, dropout 0.05, loss on
the answer only, batch 4, learning rate 1e-4, last 8 layers (attention q/k/v/o projections), seed 7.
Writes the LoRA adapter and test-set scores to /opt/ml/model (uploaded to S3 by SageMaker).
Checkpoints go to /opt/ml/checkpoints so a spot interruption resumes instead of restarting.
"""
from __future__ import annotations

import argparse
import os as _os
_os.environ.setdefault("USE_HUB_KERNELS", "0")
import json
import os
import random
import time
from pathlib import Path

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

LABELS = ("bearish", "bullish", "neutral")


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]


def encode(tok, msgs: list[dict], prefix: str, max_len: int) -> tuple[list[int], list[int]]:
    kwargs = {"enable_thinking": False} if prefix else {}
    prompt = tok.apply_chat_template(msgs[:2], tokenize=False, add_generation_prompt=True, **kwargs)
    answer = msgs[2]["content"] + tok.eos_token if not prefix else msgs[2]["content"] + "<|im_end|>"
    p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
    a_ids = tok(answer, add_special_tokens=False)["input_ids"]
    ids = (p_ids + a_ids)[:max_len]
    labels = ([-100] * len(p_ids) + a_ids)[:max_len]
    return ids, labels


def batches(rows, bs, pad_id, rnd):
    order = list(range(len(rows)))
    while True:
        rnd.shuffle(order)
        for i in range(0, len(order) - bs + 1, bs):
            chunk = [rows[j] for j in order[i:i + bs]]
            n = max(len(ids) for ids, _ in chunk)
            ids = torch.tensor([x + [pad_id] * (n - len(x)) for x, _ in chunk])
            lab = torch.tensor([y + [-100] * (n - len(y)) for _, y in chunk])
            att = torch.tensor([[1] * len(x) + [0] * (n - len(x)) for x, _ in chunk])
            yield ids, lab, att


def parse(ans: str):
    a = ans.lower()
    found = [(a.find(l), l) for l in LABELS if l in a]
    return min(found)[1] if found else None


@torch.no_grad()
def evaluate(model, tok, rows, prefix):
    model.eval()
    tok.padding_side = "left"
    gold, pred = [], []
    kwargs = {"enable_thinking": False} if prefix else {}
    for i in range(0, len(rows), 32):
        chunk = rows[i:i + 32]
        prompts = [tok.apply_chat_template(r["messages"][:2], tokenize=False, add_generation_prompt=True, **kwargs) for r in chunk]
        enc = tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to(model.device)
        out = model.generate(**enc, max_new_tokens=5, do_sample=False, pad_token_id=tok.pad_token_id)
        for r, o in zip(chunk, out):
            gold.append(r["messages"][2]["content"])
            pred.append(parse(tok.decode(o[enc["input_ids"].shape[1]:], skip_special_tokens=True)))
    acc = sum(g == p for g, p in zip(gold, pred)) / len(gold)
    f1s = []
    for c in LABELS:
        tp = sum(g == c and p == c for g, p in zip(gold, pred))
        fp = sum(g != c and p == c for g, p in zip(gold, pred))
        fn = sum(g == c and p != c for g, p in zip(gold, pred))
        pr = tp / (tp + fp) if tp + fp else 0.0
        rc = tp / (tp + fn) if tp + fn else 0.0
        f1s.append(2 * pr * rc / (pr + rc) if pr + rc else 0.0)
    return {"n": len(gold), "accuracy": round(acc, 4), "macro_f1": round(sum(f1s) / 3, 4),
            "invalid_answers": sum(p is None for p in pred)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="Qwen/Qwen2.5-1.5B-Instruct")
    ap.add_argument("--revision", default=None, help="pinned Hugging Face commit of --model (launch_sagemaker.py passes it)")
    ap.add_argument("--thinking-off-prefix", default="")
    ap.add_argument("--iters", type=int, default=1200)
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--learning-rate", type=float, default=1e-4)
    ap.add_argument("--num-layers", type=int, default=8)
    ap.add_argument("--max-seq-length", type=int, default=256)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    prefix = a.thinking_off_prefix.replace("\\n", "\n")

    torch.manual_seed(a.seed)
    data = Path(os.environ.get("SM_CHANNEL_DATA", "/opt/ml/input/data/data"))
    out = Path(os.environ.get("SM_MODEL_DIR", "/opt/ml/model"))
    ckpt = Path("/opt/ml/checkpoints")
    dev = "cuda" if torch.cuda.is_available() else "cpu"

    tok = AutoTokenizer.from_pretrained(a.model, revision=a.revision)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    # Hub kernels are code downloaded at run time; keep them off (only the pinned libraries run).
    model = AutoModelForCausalLM.from_pretrained(a.model, revision=a.revision, dtype=torch.bfloat16, use_kernels=False).to(dev)
    n_layers = model.config.num_hidden_layers
    cfg = LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                     target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
                     layers_to_transform=list(range(n_layers - a.num_layers, n_layers)))
    start = 0
    if (ckpt / "adapter_config.json").exists():
        model = PeftModel.from_pretrained(model, ckpt, is_trainable=True)
        start = json.loads((ckpt / "step.json").read_text())["step"]
    else:
        model = get_peft_model(model, cfg)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())

    train = [encode(tok, r["messages"], prefix, a.max_seq_length) for r in read_jsonl(data / "train.jsonl")]
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=a.learning_rate)
    it = batches(train, a.batch_size, tok.pad_token_id, random.Random(a.seed))
    model.train()
    t0, losses = time.time(), []
    for step in range(start, a.iters):
        ids, lab, att = (x.to(dev) for x in next(it))
        with torch.autocast(device_type="cuda", dtype=torch.bfloat16, enabled=dev == "cuda"):
            loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
        loss.backward()
        opt.step()
        opt.zero_grad()
        losses.append(loss.item())
        if (step + 1) % 100 == 0:
            print(f"step {step + 1} loss {sum(losses[-100:]) / len(losses[-100:]):.4f}", flush=True)
        if (step + 1) % 400 == 0:
            model.save_pretrained(ckpt)
            (ckpt / "step.json").write_text(json.dumps({"step": step + 1}))
    train_s = time.time() - t0

    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out / "adapter")
    scores = evaluate(model, tok, read_jsonl(data / "test.jsonl"), prefix)
    summary = {"model": a.model, "iters": a.iters, "train_seconds": round(train_s, 1),
               "trainable_params": trainable, "trainable_pct": round(100 * trainable / total, 3),
               "final_loss_100": round(sum(losses[-100:]) / max(1, len(losses[-100:])), 4), "test": scores,
               "gpu": torch.cuda.get_device_name(0) if dev == "cuda" else "cpu", "torch": torch.__version__}
    (out / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
