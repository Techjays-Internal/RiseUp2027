"""Step 6: LoRA fine-tuning on the Mac with MLX, with settings that keep the machine comfortable.

Low-stress settings (vs the 3 Dec baseline): batch 4 instead of 8 (twice the steps, same number of
examples seen), gradient checkpointing, LoRA on the last 8 layers, run at lower CPU priority (nice).
LoRA: rank 16, alpha 32 (MLX scale = alpha / rank = 2.0), dropout 0.05, loss on the answer only.

Qwen3 is trained with thinking switched off: the assistant turn is rendered as an empty think block
followed by the label, which is exactly what the chat template produces at inference time with
enable_thinking=false, so training and serving see the same text.

  python train.py --model qwen2.5-0.5b                 # full run
  python train.py --model qwen2.5-0.5b --smoke         # 20 steps on 50 examples (pipeline check)
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import time
from pathlib import Path

from common import DATA, RESULTS, ROOT, read_jsonl, rel, write_jsonl
from versions import versions

# Base models, pinned to the Hugging Face commits the published results were trained from.
MODELS = {
    "qwen2.5-0.5b": {"hf": "Qwen/Qwen2.5-0.5B-Instruct", "revision": "7ae557604adf67be50417f59c2c2f167def9a775",
                     "thinking_off_prefix": ""},
    "qwen2.5-1.5b": {"hf": "Qwen/Qwen2.5-1.5B-Instruct", "revision": "989aa7980e4cf806f80c7fef2b1adb7bc71aa306",
                     "thinking_off_prefix": ""},
    "qwen3-1.7b": {"hf": "Qwen/Qwen3-1.7B", "revision": "70d244cc86ccca08cf5af4e1e306ecf908b1ad5e",
                   "thinking_off_prefix": "<think>\n\n</think>\n\n"},
}
WORK = ROOT / "work"
SEED = 7
LORA = {"rank": 16, "scale": 2.0, "dropout": 0.05}
FULL = {"iters": 1200, "batch_size": 4, "learning_rate": 1e-4, "num_layers": 8, "max_seq_length": 256}
SMOKE = {"iters": 20, "batch_size": 4, "learning_rate": 1e-4, "num_layers": 8, "max_seq_length": 256}


def model_data(name: str, limit: int) -> Path:
    """Copy train/valid into a per-model folder, adding the thinking-off prefix where needed."""
    prefix = MODELS[name]["thinking_off_prefix"]
    out = WORK / "data" / (name + ("-smoke" if limit else ""))
    for split in ("train", "valid"):
        rows = read_jsonl(DATA / f"{split}.jsonl")
        if limit:
            rows = rows[:limit]
        if prefix:
            for r in rows:
                r["messages"][2]["content"] = prefix + r["messages"][2]["content"]
        write_jsonl(out / f"{split}.jsonl", rows)
    return out


def base_model_path(name: str) -> Path:
    """Download (or reuse from the Hugging Face cache) the pinned base-model snapshot.

    mlx_lm has no --revision flag, so the pinned snapshot directory is passed as --model instead."""
    from huggingface_hub import snapshot_download
    m = MODELS[name]
    return Path(snapshot_download(m["hf"], revision=m["revision"]))


def config(name: str, data_dir: Path, adapter_dir: Path, opts: dict, model_path: Path | None = None) -> dict:
    return {
        "model": str(model_path) if model_path else MODELS[name]["hf"], "train": True, "data": str(data_dir), "adapter_path": str(adapter_dir),
        "fine_tune_type": "lora", "seed": SEED, "mask_prompt": True, "grad_checkpoint": True,
        "lora_parameters": LORA, "steps_per_report": 50, "steps_per_eval": 200, "val_batches": 25,
        "save_every": 400, **opts,
    }


def portable_config(cfg: dict, name: str) -> dict:
    """The config as recorded in results: repo-relative paths and the pinned model ID instead of cache paths."""
    m = MODELS[name]
    return {**cfg, "model": f"{m['hf']}@{m['revision']}", "data": rel(cfg["data"]), "adapter_path": rel(cfg["adapter_path"])}


def time_command() -> list[str]:
    """Wrapper that reports peak memory: BSD time -l on macOS, GNU time -v on Linux, nothing otherwise."""
    if not os.path.exists("/usr/bin/time"):
        return []
    return ["/usr/bin/time", "-l"] if platform.system() == "Darwin" else ["/usr/bin/time", "-v"]


def peak_memory_gb(text: str) -> float | None:
    """Peak memory from the time wrapper's output.

    macOS: "<bytes>  peak memory footprint" (includes MLX unified-memory buffers);
    Linux (GNU time -v): "Maximum resident set size (kbytes): <n>"."""
    footprint = re.findall(r"(\d+)\s+peak memory footprint", text)
    if footprint:
        return round(int(footprint[-1]) / 1e9, 2)
    rss = re.findall(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    if rss:
        return round(int(rss[-1]) * 1024 / 1e9, 2)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(MODELS), required=True)
    ap.add_argument("--smoke", action="store_true", help="20 steps on 50 examples to check the pipeline")
    a = ap.parse_args()

    tag = a.model + ("-smoke" if a.smoke else "")
    data_dir = model_data(a.model, 50 if a.smoke else 0)
    adapter_dir = WORK / "adapters" / tag
    adapter_dir.mkdir(parents=True, exist_ok=True)
    cfg = config(a.model, data_dir, adapter_dir, SMOKE if a.smoke else FULL, model_path=base_model_path(a.model))
    cfg_path = WORK / f"{tag}-lora.yaml"
    cfg_path.write_text(json.dumps(cfg, indent=2))      # JSON is valid YAML
    log_path = WORK / f"{tag}-train.log"

    t0 = time.perf_counter()
    with open(log_path, "w") as log:
        proc = subprocess.run([*time_command(), "nice", "-n", "10", sys.executable, "-m", "mlx_lm", "lora",
                               "-c", str(cfg_path)], stdout=log, stderr=subprocess.STDOUT, check=False)
    seconds = time.perf_counter() - t0
    text = re.sub(r"\x1b\[[0-9;]*m", "", log_path.read_text()).replace("\r", "\n")
    if proc.returncode != 0:
        sys.exit(f"training failed ({proc.returncode}); see {rel(log_path)}\n" + text[-2000:])

    val = [float(x) for x in re.findall(r"^\s*\d+\s+val ([0-9.]+)", text, flags=re.M)]
    train_loss = [float(x) for x in re.findall(r"^\s*\d+\s+([0-9.]+) [▼▲=]", text, flags=re.M)]
    summary = {
        "name": tag, "base_model": MODELS[a.model]["hf"], "base_model_revision": MODELS[a.model]["revision"],
        "config": portable_config(cfg, a.model), "seconds": round(seconds, 1),
        "peak_memory_gb": peak_memory_gb(text), "first_val_loss": val[0] if val else None,
        "final_val_loss": val[-1] if val else None, "final_train_loss": train_loss[-1] if train_loss else None,
        "trainable": next(iter(re.findall(r"Trainable parameters: ([0-9.]+%) \(([0-9.]+M)", text)), None),
        "versions": versions(),
    }
    out = (WORK if a.smoke else RESULTS) / f"train-{tag}.json"
    out.write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("name", "seconds", "peak_memory_gb", "first_val_loss",
                                              "final_val_loss", "trainable")}))


if __name__ == "__main__":
    main()
