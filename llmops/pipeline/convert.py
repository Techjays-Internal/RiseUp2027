"""Step 7: merge the LoRA adapter into the base model, convert to GGUF and compress to 4-bit.

  fuse      mlx_lm fuse: base model (bf16) + adapter -> merged Hugging Face model
  convert   llama.cpp convert_hf_to_gguf.py (release b13004, same as the AWS model image) -> f16 GGUF
  quantize  llama-quantize -> Q4_K_M GGUF (about 4x smaller; the f16 file is kept to measure the loss)

All steps run at lower CPU priority. Outputs go to llmops/work/ (git-ignored).

  python convert.py --model qwen2.5-0.5b [--smoke]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from common import RESULTS, rel, sha256
from train import MODELS, WORK, base_model_path
from versions import versions

LLAMA_CPP = Path(os.environ.get("LLAMA_CPP_DIR", Path.home() / ".cache/infra-pilot/llama.cpp-b13004"))


def run(cmd: list[str]) -> float:
    t0 = time.perf_counter()
    r = subprocess.run(["nice", "-n", "10", *cmd], capture_output=True, text=True, check=False)
    if r.returncode != 0:
        sys.exit(f"failed: {' '.join(cmd)}\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return round(time.perf_counter() - t0, 1)


def quantize_version(quantize: str) -> str | None:
    """First line of `llama-quantize --version` (llama.cpp prints it on stderr or stdout depending on build)."""
    r = subprocess.run([quantize, "--version"], capture_output=True, text=True, check=False)
    lines = (r.stderr + r.stdout).strip().splitlines()
    return lines[0] if lines else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(MODELS), required=True)
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--keep-fused", action="store_true", help="keep the merged HF model (needed for Bedrock import)")
    ap.add_argument("--base", action="store_true", help="convert the base model without an adapter (the 'before' model)")
    a = ap.parse_args()

    tag = a.model + ("-base" if a.base else "") + ("-smoke" if a.smoke else "")
    adapter = WORK / "adapters" / tag
    fused = WORK / "fused" / tag
    gguf = WORK / "gguf"
    gguf.mkdir(parents=True, exist_ok=True)
    f16, q4 = gguf / f"{tag}-f16.gguf", gguf / f"{tag}-q4_k_m.gguf"
    quantize = (os.environ.get("LLAMA_QUANTIZE") or shutil.which("llama-quantize")
                or sys.exit("llama-quantize not found: brew install llama.cpp, or build the checkout (see setup.sh)"))
    if not (LLAMA_CPP / "convert_hf_to_gguf.py").exists():
        sys.exit(f"{LLAMA_CPP}/convert_hf_to_gguf.py not found: run llmops/setup.sh (checks out llama.cpp b13004)")

    times = {}
    base = base_model_path(a.model)  # pinned revision (train.MODELS)
    if a.base:
        fused = base
        a.keep_fused = True          # never delete the Hugging Face cache
    else:
        times["fuse"] = run([sys.executable, "-m", "mlx_lm", "fuse", "--model", str(base),
                             "--adapter-path", str(adapter), "--save-path", str(fused)])
    times |= {
        "convert": run([sys.executable, str(LLAMA_CPP / "convert_hf_to_gguf.py"), str(fused),
                        "--outtype", "f16", "--outfile", str(f16)]),
        "quantize": run([quantize, str(f16), str(q4), "Q4_K_M"]),
    }
    if not a.keep_fused:
        shutil.rmtree(fused, ignore_errors=True)

    summary = {
        "name": tag, "base_model": MODELS[a.model]["hf"], "base_model_revision": MODELS[a.model]["revision"],
        "seconds": times,
        "files": {p.name: {"mb": round(p.stat().st_size / 1e6, 1), "sha256": sha256(p)} for p in (f16, q4)},
        "llama_cpp_convert": LLAMA_CPP.name,
        "llama_quantize": quantize_version(quantize),
        "versions": versions(),
    }
    (WORK if a.smoke else RESULTS).joinpath(f"convert-{tag}.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("name", "seconds", "files")}), "->", rel(gguf))


if __name__ == "__main__":
    main()
