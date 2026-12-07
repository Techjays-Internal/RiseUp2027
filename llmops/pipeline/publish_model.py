"""Release gate + publish: put a fine-tuned GGUF into the LLM stack's model image context.

The model is published only if every release-gate check in release.json passes:

  1. artefact    the GGUF's sha256 equals the one recorded when it was converted (convert-<tag>.json)
  2. evaluation  the score file is a full test-split run (>= min_test_items, right split and shots)
  3. validity    invalid answers are below max_invalid_rate
  4. floor       test macro F1 >= floor
  5. no regression vs the model card currently in the image context (macro F1 >= current - max_regression)
  6. no regression vs the registry PRODUCTION version (only with --compare-registry; needs AWS read access)

A PASS/FAIL table is printed; any FAIL exits 1 and nothing is copied. On PASS the GGUF, its sha256
sidecar (checked again by the image build) and a model card (scores, sha256, version, gate result)
are written to --dest. With --push-registry the same version is also pushed to the S3 registry
(dry run unless --execute).

    python publish_model.py qwen2.5-1.5b --gate-only
    python publish_model.py qwen2.5-1.5b                          # gate, then publish into the stack
    python publish_model.py qwen2.5-1.5b --compare-registry --push-registry --execute
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from registry import LLMOPS, RESULTS, WORK, Registry, file_sha256, make_version, score_summary

PIPELINE = Path(__file__).resolve().parent
POLICY = PIPELINE / "release.json"
DEFAULT_DEST = LLMOPS.parent / "stacks" / "llm-gateway-demo" / "model"


@dataclass
class Check:
    name: str
    passed: bool
    detail: str


def load_policy(path: Path = POLICY) -> dict:
    return json.loads(path.read_text())


def evaluate_gate(policy: dict, score: dict, file_sha: str, convert_sha: str | None,
                  current_card: dict | None, registry_card: dict | None = None,
                  check_registry: bool = False) -> list[Check]:
    """Pure release-gate logic (no I/O) so it can be unit tested."""
    g = policy["release_gate"]
    f1 = float(score.get("macro_f1", 0.0))
    n = int(score.get("n", 0))
    checks = [
        Check("artefact sha256", convert_sha is not None and file_sha == convert_sha,
              f"file {file_sha[:12]} vs convert record {(convert_sha or 'missing')[:12]}"),
        Check("full test evaluation",
              n >= g["min_test_items"] and score.get("split") == g["split"] and score.get("shots") == g["shots"],
              f"n={n} (min {g['min_test_items']}), split={score.get('split')}, shots={score.get('shots')}"),
    ]
    invalid_rate = score.get("invalid_answers", 0) / n if n else 1.0
    checks.append(Check("invalid answers", invalid_rate <= g["max_invalid_rate"],
                        f"{invalid_rate:.3f} (max {g['max_invalid_rate']})"))
    checks.append(Check("macro F1 floor", f1 >= g["floor"], f"{f1:.4f} >= {g['floor']}"))

    def vs(label: str, card: dict | None) -> Check:
        if not card or card.get("test_macro_f1") is None:
            return Check(f"no regression vs {label}", True, "no current model: first release")
        cur = float(card["test_macro_f1"])
        same = " (same file)" if card.get("sha256") == file_sha else ""
        return Check(f"no regression vs {label}", f1 >= cur - g["max_regression"] - 1e-9,
                     f"{f1:.4f} vs {cur:.4f} (max drop {g['max_regression']}){same}")

    checks.append(vs("published card", current_card))
    if check_registry:
        checks.append(vs("registry PRODUCTION", registry_card))
    return checks


def print_table(checks: list[Check]) -> bool:
    ok = all(c.passed for c in checks)
    w = max(len(c.name) for c in checks)
    print(f"{'CHECK':<{w}}  RESULT  DETAIL")
    for c in checks:
        print(f"{c.name:<{w}}  {'PASS' if c.passed else 'FAIL':<6}  {c.detail}")
    print(f"RELEASE GATE: {'PASS' if ok else 'FAIL'}")
    return ok


def build_card(tag: str, sha: str, score: dict, policy: dict | None = None, checks: list[Check] | None = None) -> dict:
    train_path = RESULTS / f"train-{tag}.json"
    train = json.loads(train_path.read_text()) if train_path.exists() else {}
    policy = policy or load_policy()
    card = {
        "name": policy["model_name"], "tag": tag, "version": make_version(sha), "sha256": sha,
        "base_model": train.get("base_model"), "method": "LoRA (MLX), merged, GGUF Q4_K_M",
        "dataset": "zeroshot/twitter-financial-news-sentiment (MIT)", "labels": ["bearish", "bullish", "neutral"],
        "test_n": score.get("n"), "test_accuracy": score.get("accuracy"), "test_macro_f1": score.get("macro_f1"),
        "score_file": f"llmops/results/{tag}-ft-q4-test-0shot.json",
        "training_commit": (train.get("versions") or {}).get("git_commit"),
        "license": "Apache-2.0 (base model)",
        "published_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    if checks is not None:
        card["release_gate"] = {"policy": policy["release_gate"], "passed": all(c.passed for c in checks),
                                "checks": [{"name": c.name, "passed": c.passed, "detail": c.detail} for c in checks]}
    return card


def _registry(region: str) -> Registry:
    import boto3

    from registry import default_bucket
    session = boto3.Session(region_name=region)
    return Registry(session.client("s3"), default_bucket(session.client("sts")), load_policy()["model_name"])



def pin_dockerfile_sha(dockerfile: Path, sha: str) -> None:
    """Pin the released model's sha256 in the image build (ARG MODEL_SHA256=...), so a different
    model file fails the build until a reviewed release updates the pin."""
    if not dockerfile.exists():
        return
    import re
    text = dockerfile.read_text()
    new, n = re.subn(r"^ARG MODEL_SHA256=[0-9a-f]{64}$", f"ARG MODEL_SHA256={sha}", text, flags=re.M)
    if n == 1 and new != text:
        dockerfile.write_text(new)
        print(f"pinned MODEL_SHA256={sha[:12]}… in {dockerfile.name}")

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tag", help="model tag, e.g. qwen2.5-1.5b")
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST, help="model image context (default: in-repo stack)")
    ap.add_argument("--policy", type=Path, default=POLICY)
    ap.add_argument("--gguf", type=Path, default=None, help="default llmops/work/gguf/<tag>-q4_k_m.gguf")
    ap.add_argument("--score", type=Path, default=None, help="default llmops/results/<tag>-ft-q4-test-0shot.json")
    ap.add_argument("--gate-only", action="store_true", help="evaluate the gate, change nothing")
    ap.add_argument("--compare-registry", action="store_true", help="also gate against registry PRODUCTION (AWS read)")
    ap.add_argument("--push-registry", action="store_true", help="after publishing, push the version to the registry")
    ap.add_argument("--execute", action="store_true", help="with --push-registry: really upload (default dry run)")
    ap.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    a = ap.parse_args(argv)

    policy = load_policy(a.policy)
    gguf = a.gguf or WORK / "gguf" / f"{a.tag}-q4_k_m.gguf"
    score_path = a.score or RESULTS / f"{a.tag}-ft-q4-test-0shot.json"
    convert_path = RESULTS / f"convert-{a.tag}.json"
    for p in (gguf, score_path, convert_path):
        if not p.is_file():
            print(f"missing {p} (run run_local_pipeline.sh / score.py first)", file=sys.stderr)
            return 1

    score = json.loads(score_path.read_text())
    convert_sha = json.loads(convert_path.read_text()).get("files", {}).get(gguf.name, {}).get("sha256")
    print(f"hashing {gguf.name} ...", flush=True)
    sha = file_sha256(gguf)
    card_path = a.dest / "model-card.json"
    current = json.loads(card_path.read_text()) if card_path.is_file() else None
    reg, reg_card = None, None
    if a.compare_registry or a.push_registry:
        reg = _registry(a.region)
    if a.compare_registry:
        prod = reg.get_production()
        reg_card = reg.get_card(prod["version"]) if prod else None

    checks = evaluate_gate(policy, score, sha, convert_sha, current, reg_card, a.compare_registry)
    if not print_table(checks):
        return 1
    card = build_card(a.tag, sha, score, policy, checks)
    if a.gate_only:
        print(f"gate only: would publish {card['version']} to {a.dest}")
        return 0

    a.dest.mkdir(parents=True, exist_ok=True)
    target = a.dest / "model.gguf"
    if not (target.is_file() and file_sha256(target) == sha):
        shutil.copyfile(gguf, target)
    (a.dest / "model.gguf.sha256").write_text(f"{sha}  model.gguf\n")
    pin_dockerfile_sha(a.dest / "Dockerfile", sha)
    card_path.write_text(json.dumps(card, indent=2) + "\n")
    print(f"published {card['version']} ({a.tag}, macro F1 {card['test_macro_f1']}) to {a.dest}")

    if a.push_registry:
        reg.push(gguf, card, score_summary(score), card["version"], sha, execute=a.execute)
        if not a.execute:
            print("registry push was a dry run (add --execute)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
