"""Week 2 Wednesday: the fine-tuning step itself.

Real (not dry-run) LoRA fine-tune of Qwen2.5-0.5B-Instruct on CPU, for the
3-class financial-sentiment task, using the train split prepare_data.py wrote
(never the held-out split -- evaluate.py is the only script allowed to touch
that). Hyperparameters live in config.yaml and are explained in DECISIONS.md.

Output, versioned (see DECISIONS.md "Fine-tuned model artifact versioning"):
  finetuning/output/adapter/        -- just the trained LoRA weights
  finetuning/output/merged_model/   -- base model + LoRA merged in, ready to
                                        load directly with AutoModelForCausalLM
                                        (this is what serving/finetuned_server
                                        mounts and serves)
  finetuning/output/manifest.json   -- version tag + SHA-256 of the merged
                                        model files + the config used
  finetuning/output/training_log.txt
"""

import hashlib
import json
import random
import time
from pathlib import Path

import torch
import yaml
from peft import LoraConfig, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

HERE = Path(__file__).parent
CONFIG_PATH = HERE / "config.yaml"
TRAIN_PATH = HERE / "data" / "train.jsonl"
HF_CACHE = HERE / "hf_cache"
OUTPUT_DIR = HERE / "output"
ADAPTER_DIR = OUTPUT_DIR / "adapter"
MERGED_DIR = OUTPUT_DIR / "merged_model"
MANIFEST_PATH = OUTPUT_DIR / "manifest.json"
LOG_PATH = OUTPUT_DIR / "training_log.txt"


def load_config() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text())


def load_train_rows(cfg: dict) -> list[dict]:
    rows = [json.loads(line) for line in TRAIN_PATH.open() if line.strip()]
    rng = random.Random(cfg["seed"])
    rng.shuffle(rows)
    return rows[: cfg["max_train_examples"]]


def build_example(tokenizer, cfg: dict, sentence: str, label: str) -> dict:
    """One training example, with loss masked over the prompt so the model is
    only trained to predict the label word, not to reproduce the prompt."""
    user_turn = [{"role": "user", "content": cfg["prompt_template"].format(sentence=sentence)}]
    full_turns = user_turn + [{"role": "assistant", "content": label}]

    prompt_text = tokenizer.apply_chat_template(user_turn, tokenize=False, add_generation_prompt=True)
    full_text = tokenizer.apply_chat_template(full_turns, tokenize=False, add_generation_prompt=False)

    max_len = cfg["training"]["max_seq_length"]
    prompt_ids = tokenizer(prompt_text, truncation=True, max_length=max_len)["input_ids"]
    full_ids = tokenizer(full_text, truncation=True, max_length=max_len)["input_ids"]

    prompt_len = min(len(prompt_ids), len(full_ids))
    labels = [-100] * prompt_len + full_ids[prompt_len:]
    return {"input_ids": full_ids, "labels": labels}


def collate(batch: list[dict], pad_token_id: int) -> dict:
    max_len = max(len(ex["input_ids"]) for ex in batch)
    input_ids, labels, attention_mask = [], [], []
    for ex in batch:
        pad_len = max_len - len(ex["input_ids"])
        input_ids.append(ex["input_ids"] + [pad_token_id] * pad_len)
        labels.append(ex["labels"] + [-100] * pad_len)
        attention_mask.append([1] * len(ex["input_ids"]) + [0] * pad_len)
    return {
        "input_ids": torch.tensor(input_ids),
        "labels": torch.tensor(labels),
        "attention_mask": torch.tensor(attention_mask),
    }


def hash_directory(path: Path) -> str:
    h = hashlib.sha256()
    for f in sorted(path.rglob("*")):
        if f.is_file():
            h.update(str(f.relative_to(path)).encode())
            h.update(f.read_bytes())
    return h.hexdigest()


def main() -> None:
    cfg = load_config()
    HF_CACHE.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    log_lines = [f"config: {json.dumps(cfg, indent=2)}"]

    print(f"Loading base model {cfg['base_model']} (first run downloads ~1GB)...")
    tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"], cache_dir=HF_CACHE)
    model = AutoModelForCausalLM.from_pretrained(
        cfg["base_model"], cache_dir=HF_CACHE, torch_dtype=torch.float32
    )

    lora_cfg = LoraConfig(
        r=cfg["lora"]["r"],
        lora_alpha=cfg["lora"]["alpha"],
        lora_dropout=cfg["lora"]["dropout"],
        target_modules=cfg["lora"]["target_modules"],
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora_cfg)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    log_lines.append(f"trainable params: {trainable:,} / {total:,} ({100 * trainable / total:.2f}%)")
    print(log_lines[-1])

    rows = load_train_rows(cfg)
    examples = [build_example(tokenizer, cfg, r["sentence"], r["label"]) for r in rows]
    log_lines.append(f"training on {len(examples)} examples")
    print(log_lines[-1])

    t_cfg = cfg["training"]
    batch_size = t_cfg["per_device_train_batch_size"]
    accum_steps = t_cfg["gradient_accumulation_steps"]
    optimizer = torch.optim.AdamW(model.parameters(), lr=t_cfg["learning_rate"])

    model.train()
    start = time.time()
    global_step = 0
    for epoch in range(t_cfg["num_train_epochs"]):
        random.Random(cfg["seed"] + epoch).shuffle(examples)
        for i in range(0, len(examples), batch_size):
            batch = collate(examples[i : i + batch_size], tokenizer.pad_token_id or tokenizer.eos_token_id)
            outputs = model(**batch)
            loss = outputs.loss / accum_steps
            loss.backward()

            if (i // batch_size + 1) % accum_steps == 0:
                optimizer.step()
                optimizer.zero_grad()

            global_step += 1
            if global_step % t_cfg["logging_steps"] == 0:
                line = f"epoch {epoch} step {global_step} loss {outputs.loss.item():.4f}"
                print(line)
                log_lines.append(line)

    elapsed = time.time() - start
    log_lines.append(f"training wall time: {elapsed:.1f}s")
    print(log_lines[-1])

    print("Saving LoRA adapter...")
    model.save_pretrained(ADAPTER_DIR)

    print("Merging LoRA into base weights for serving...")
    merged = model.merge_and_unload()
    merged.save_pretrained(MERGED_DIR)
    tokenizer.save_pretrained(MERGED_DIR)

    adapter_sha256 = hash_directory(ADAPTER_DIR)
    merged_sha256 = hash_directory(MERGED_DIR)

    manifest = {
        "version": cfg["model_version"],
        "base_model": cfg["base_model"],
        "task": "financial sentiment (negative/neutral/positive)",
        "dataset_card": "finetuning/data/DATA_CARD.json",
        "n_train_examples": len(examples),
        "config": cfg,
        "adapter_sha256": adapter_sha256,
        "merged_model_sha256": merged_sha256,
        "trained_at_unix": time.time(),
        "training_wall_time_seconds": elapsed,
    }
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2))
    LOG_PATH.write_text("\n".join(log_lines) + "\n")

    print(f"\nDone. Manifest written to {MANIFEST_PATH}")
    print(f"version={manifest['version']} merged_model_sha256={merged_sha256[:16]}...")


if __name__ == "__main__":
    main()
