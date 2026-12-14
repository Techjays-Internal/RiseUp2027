"""Step 1: download the pinned dataset and model (config.yaml) into llmops/.cache."""
from pathlib import Path

import yaml
from huggingface_hub import hf_hub_download, snapshot_download

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / ".cache"
cfg = yaml.safe_load((HERE / "config.yaml").read_text())

for name in (cfg["dataset"]["train_file"], cfg["dataset"]["heldout_file"]):
    p = hf_hub_download(cfg["dataset"]["repo"], name, repo_type="dataset",
                        revision=cfg["dataset"]["revision"], local_dir=CACHE / "data-raw")
    print("dataset:", p)

p = snapshot_download(cfg["model"]["repo"], revision=cfg["model"]["revision"],
                      local_dir=CACHE / "base-model",
                      allow_patterns=["*.json", "*.safetensors", "*.txt", "LICENSE", "merges.txt"])
print("model:", p)
