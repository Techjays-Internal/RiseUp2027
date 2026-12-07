"""QLoRA fine-tune of the base model on banking77 train, single GPU, inside pipeline/Dockerfile.

Writes:
  /work/results/train/<run>/   config.json, log_history.json, metrics.json (committed as evidence)
  /adapters/<version>/          the LoRA adapter; version = first 12 hex of its weights' sha256
  /adapters/current             symlink to the newest version (what vLLM serves as model "ft")

Only the assistant's answer is in the loss (completion-only), and the prompt is the same one every
model sees at evaluation time (pipeline/prompt.py).
"""
import argparse, datetime, hashlib, json, os, pathlib, shutil, sys, time

import torch
from datasets import load_dataset
from peft import LoraConfig
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from trl import DataCollatorForCompletionOnlyLM, SFTConfig, SFTTrainer

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from prompt import build_messages  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--base-model", default=os.environ.get("BASE_MODEL", "Qwen/Qwen2.5-7B-Instruct"))
ap.add_argument("--revision", default=os.environ.get("BASE_REVISION", "a09a35458c702b33eeacc393d103063234e8bc28"))
ap.add_argument("--data", default="/work/data")
ap.add_argument("--results", default="/work/results/train")
ap.add_argument("--adapters", default="/adapters")
ap.add_argument("--epochs", type=float, default=1.0)
ap.add_argument("--max-steps", type=int, default=-1, help="cap for a smoke run; -1 = full epochs")
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--rank", type=int, default=16)
ap.add_argument("--batch", type=int, default=4)
ap.add_argument("--grad-accum", type=int, default=4)
ap.add_argument("--max-seq", type=int, default=1024)
ap.add_argument("--val-rows", type=int, default=300)
args = ap.parse_args()

run = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
out = pathlib.Path(args.results) / run
out.mkdir(parents=True, exist_ok=True)
labels = json.loads(pathlib.Path(args.data, "labels.json").read_text())

tok = AutoTokenizer.from_pretrained(args.base_model, revision=args.revision)
tok.pad_token = tok.pad_token or tok.eos_token


def fmt(batch):
    return [tok.apply_chat_template(build_messages(t, labels) + [{"role": "assistant", "content": l}], tokenize=False)
            for t, l in zip(batch["text"], batch["label"])]


ds = load_dataset("json", data_files={"train": f"{args.data}/train.jsonl", "val": f"{args.data}/val.jsonl"})
val = ds["val"].select(range(min(args.val_rows, len(ds["val"]))))

model = AutoModelForCausalLM.from_pretrained(
    args.base_model, revision=args.revision, device_map="auto", torch_dtype=torch.bfloat16,
    attn_implementation="sdpa",
    quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                           bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True))

lora = LoraConfig(r=args.rank, lora_alpha=2 * args.rank, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
                  target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"])

# Loss on the answer only: everything up to and including the assistant header is masked.
collator = DataCollatorForCompletionOnlyLM(
    response_template=tok.encode("<|im_start|>assistant\n", add_special_tokens=False), tokenizer=tok)

cfg = SFTConfig(
    output_dir=str(out / "checkpoints"), num_train_epochs=args.epochs, max_steps=args.max_steps,
    per_device_train_batch_size=args.batch, per_device_eval_batch_size=args.batch,
    gradient_accumulation_steps=args.grad_accum, learning_rate=args.lr, lr_scheduler_type="cosine",
    warmup_ratio=0.03, weight_decay=0.0, bf16=True, gradient_checkpointing=True,
    gradient_checkpointing_kwargs={"use_reentrant": False}, max_seq_length=args.max_seq, packing=False,
    logging_steps=10, eval_strategy="steps", eval_steps=100, save_strategy="no", report_to=[], seed=42)

trainer = SFTTrainer(model=model, args=cfg, train_dataset=ds["train"], eval_dataset=val, processing_class=tok,
                     formatting_func=fmt, data_collator=collator, peft_config=lora)

t0 = time.time()
torch.cuda.reset_peak_memory_stats()
result = trainer.train()
final_eval = trainer.evaluate()
elapsed = time.time() - t0

# Save, hash, version, point "current" at it.
tmp = out / "adapter"
trainer.model.save_pretrained(tmp)
weights = next(tmp.glob("adapter_model.*"))
version = hashlib.sha256(weights.read_bytes()).hexdigest()[:12]
dest = pathlib.Path(args.adapters) / version
if dest.exists():
    shutil.rmtree(dest)
shutil.copytree(tmp, dest)
(dest / "VERSION.json").write_text(json.dumps({"version": version, "run": run, "base_model": args.base_model,
                                               "base_revision": args.revision}, indent=2))
current = pathlib.Path(args.adapters) / "current"
if current.is_symlink() or current.exists():
    current.unlink()
current.symlink_to(version)
shutil.rmtree(tmp)
shutil.rmtree(out / "checkpoints", ignore_errors=True)

(out / "config.json").write_text(json.dumps({**vars(args), "run": run, "lora": {
    "r": lora.r, "alpha": lora.lora_alpha, "dropout": lora.lora_dropout, "targets": sorted(lora.target_modules)},
    "quantisation": "4-bit nf4, double quant, bf16 compute", "effective_batch": args.batch * args.grad_accum,
    "train_rows": len(ds["train"]), "val_rows_for_eval": len(val)}, indent=2))
(out / "log_history.json").write_text(json.dumps(trainer.state.log_history, indent=1))
(out / "metrics.json").write_text(json.dumps({
    "adapter_version": version, "train_loss": result.training_loss, "final_eval_loss": final_eval.get("eval_loss"),
    "steps": trainer.state.global_step, "wall_clock_s": round(elapsed, 1),
    "gpu": torch.cuda.get_device_name(0), "peak_gpu_mem_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
    "torch": torch.__version__}, indent=2))
print(json.dumps({"run": run, "adapter_version": version, "eval_loss": final_eval.get("eval_loss"),
                  "minutes": round(elapsed / 60, 1)}))
