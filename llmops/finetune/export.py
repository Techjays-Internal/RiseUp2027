"""Step 4: version the models for serving.

  1. merge the LoRA adapter into the base weights (mlx_lm fuse)
  2. convert base and fine-tuned to GGUF and quantise both the same way (Q4_K_M), with
     llama.cpp's own tools image, pinned by digest
  3. name each file by role, version and content hash, and write manifest.json: what each file
     was built from (model and dataset revisions, config hash, adapter hash) and its sha256

Outputs: .cache/release/*.gguf + manifest.json (uploaded by scripts/aws/model-release.sh);
a copy of the manifest goes to results/model-manifest.json (committed).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
LLMOPS = HERE.parent
CACHE = LLMOPS / ".cache"
cfg = yaml.safe_load((HERE / "config.yaml").read_text())
LLAMA_TOOLS = "ghcr.io/ggml-org/llama.cpp@sha256:dfd58d0654c60df4572727b8411acb02ef65c8d1023f716fd9de9f64e4c8e29f"
VERSION = "v1"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run(*cmd: str) -> None:
    print("+", " ".join(cmd).replace(str(LLMOPS), "llmops"), flush=True)
    subprocess.run(cmd, check=True)


def to_gguf(hf_dir: Path, out: Path) -> None:
    """HF safetensors -> f16 GGUF -> Q4_K_M GGUF, inside the llama.cpp tools image."""
    work = CACHE / "gguf-work"
    work.mkdir(exist_ok=True)
    f16 = work / f"{out.stem}-f16.gguf"
    mounts = ["-v", f"{hf_dir}:/in:ro", "-v", f"{work}:/work", "-v", f"{out.parent}:/out"]
    run("docker", "run", "--rm", *mounts, LLAMA_TOOLS, "--convert", "/in", "--outtype", "f16",
        "--outfile", f"/work/{f16.name}")
    run("docker", "run", "--rm", *mounts, LLAMA_TOOLS, "--quantize", f"/work/{f16.name}",
        f"/out/{out.name}", cfg["serve"]["quant"])
    f16.unlink()


def main() -> None:
    base, adapter, fused = CACHE / "base-model", CACHE / "adapter", CACHE / "fused-model"
    release = CACHE / "release"
    if not (adapter / "adapters.safetensors").exists():
        sys.exit("no adapter: run finetune/train.py first")
    shutil.rmtree(fused, ignore_errors=True)
    shutil.rmtree(release, ignore_errors=True)
    release.mkdir(parents=True)

    run(sys.executable, "-m", "mlx_lm", "fuse", "--model", str(base), "--adapter-path", str(adapter),
        "--save-path", str(fused))
    # LoRA never touches the tokenizer. Use the base model's own tokenizer files: mlx_lm saves
    # tokenizer_config.json in the transformers 5 format, which llama.cpp's converter can't read.
    for f in ("tokenizer.json", "tokenizer_config.json", "vocab.json", "merges.txt"):
        if (base / f).exists():
            shutil.copy(base / f, fused / f)

    config_hash = hashlib.sha256((HERE / "config.yaml").read_bytes()).hexdigest()[:12]
    adapter_hash = sha256(adapter / "adapters.safetensors")[:12]
    quant = cfg["serve"]["quant"].lower()
    files = {
        "base": (base, f"bos-finsent-base-qwen2.5-1.5b-{quant}.gguf", "upstream"),
        "ft": (fused, f"bos-finsent-ft-qwen2.5-1.5b-{VERSION}-{adapter_hash}-{quant}.gguf", VERSION),
    }
    manifest = {
        "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "task": "financial news headline sentiment (bearish, bullish, neutral)",
        "base_model": {"repo": cfg["model"]["repo"], "revision": cfg["model"]["revision"], "licence": "Apache-2.0"},
        "dataset": {"repo": cfg["dataset"]["repo"], "revision": cfg["dataset"]["revision"], "licence": "MIT"},
        "finetune": {"config_sha256_12": config_hash, "adapter_sha256_12": adapter_hash,
                     "method": "LoRA (mlx_lm)", "settings": cfg["train"]},
        "quantisation": cfg["serve"]["quant"],
        "converter_image": LLAMA_TOOLS,
        "files": {},
    }
    for role, (src, name, version) in files.items():
        to_gguf(src, release / name)
        manifest["files"][role] = {"file": name, "version": version, "bytes": (release / name).stat().st_size,
                                   "sha256": sha256(release / name)}
        print(f"{role}: {name} {manifest['files'][role]['bytes'] / 1e9:.2f} GB", flush=True)
    shutil.copy(adapter / "adapters.safetensors", release / f"adapter-{VERSION}-{adapter_hash}.safetensors")
    shutil.copy(adapter / "adapter_config.json", release / f"adapter-{VERSION}-{adapter_hash}.json")

    text = json.dumps(manifest, indent=2) + "\n"
    (release / "manifest.json").write_text(text)
    (LLMOPS / "results" / "model-manifest.json").write_text(text)
    print(text)


if __name__ == "__main__":
    main()
