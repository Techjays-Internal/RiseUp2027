"""Step 3: LoRA fine-tune with MLX on Apple silicon. Settings come from config.yaml (train:).

Writes the adapter to .cache/adapter and the full training log to results/training/train.log.
"""
import subprocess
import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
LLMOPS = HERE.parent
cfg = yaml.safe_load((HERE / "config.yaml").read_text())
t = cfg["train"]

mlx_cfg = {
    "model": str(LLMOPS / ".cache" / "base-model"),
    "train": True,
    "data": str(LLMOPS / ".cache" / "data"),
    "adapter_path": str(LLMOPS / ".cache" / "adapter"),
    "fine_tune_type": t["fine_tune_type"],
    "num_layers": t["num_layers"],
    "batch_size": t["batch_size"],
    "iters": t["iters"],
    "learning_rate": t["learning_rate"],
    "lr_schedule": {"name": "cosine_decay", "warmup": t["warmup"], "warmup_init": 1e-7,
                    "arguments": [t["learning_rate"], t["iters"], 1e-6]},
    "lora_parameters": {"rank": t["lora_rank"], "scale": t["lora_scale"], "dropout": t["lora_dropout"]},
    "max_seq_length": t["max_seq_length"],
    "steps_per_report": 20,
    "steps_per_eval": t["steps_per_eval"],
    "val_batches": t["val_batches"],
    "save_every": t["save_every"],
    "grad_checkpoint": t["grad_checkpoint"],
    "mask_prompt": True,          # loss only on the answer word, not on the system prompt and headline
    "seed": cfg["seed"],
}
out = LLMOPS / "results" / "training"
out.mkdir(parents=True, exist_ok=True)
(LLMOPS / ".cache" / "mlx-lora.yaml").write_text(yaml.safe_dump(mlx_cfg, sort_keys=False))
(out / "mlx-lora.yaml").write_text(
    yaml.safe_dump(mlx_cfg, sort_keys=False).replace(str(LLMOPS), "llmops"))

with open(out / "train.log", "w") as log:
    p = subprocess.Popen([sys.executable, "-m", "mlx_lm", "lora", "--config",
                          str(LLMOPS / ".cache" / "mlx-lora.yaml")],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        line = line.replace(str(LLMOPS), "llmops")
        print(line, end="", flush=True)
        log.write(line)
    sys.exit(p.wait())
