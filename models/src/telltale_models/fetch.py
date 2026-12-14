"""Download the third-party models M05 uses, at pinned revisions, after a license check.

    uv run python -m telltale_models.fetch [--dest models/artifacts] [names...]

Writes ``<dest>/hf/<name>/`` for base encoders and ``<dest>/interim/<name>/`` (with a
``meta.json``, see ``backends.py``) for the interim injection classifier (DECISIONS.md D-01).
A model whose Hub license is not in the permissive allowlist is refused.
"""

from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

PERMISSIVE = {"apache-2.0", "mit", "bsd-2-clause", "bsd-3-clause", "cc-by-4.0", "cc0-1.0"}
DEFAULT_DEST = Path(__file__).resolve().parents[2] / "artifacts"


@dataclass(frozen=True)
class Registered:
    name: str
    repo: str
    revision: str
    license: str
    kind: str  # "base" | "interim"
    patterns: tuple[str, ...]


REGISTRY: dict[str, Registered] = {
    r.name: r
    for r in [
        Registered(
            "modernbert-base",
            "answerdotai/ModernBERT-base",
            "8949b909ec900327062f0ebf497f51aef5e6f0c8",
            "apache-2.0",
            "base",
            (
                "config.json",
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "README.md",
            ),
        ),
        Registered(
            "protectai-deberta-v3-injection-v2",
            "protectai/deberta-v3-base-prompt-injection-v2",
            "90c9989b1a342275dd0d1a95aad283c04e075671",
            "apache-2.0",
            "interim",
            (
                "LICENSE",
                "README.md",
                "onnx/*",
                "config.json",
                "model.safetensors",
                "tokenizer.json",
                "tokenizer_config.json",
                "special_tokens_map.json",
                "added_tokens.json",
                "spm.model",
            ),
        ),
        Registered(
            "laya",
            "convaiinnovations/laya",
            "ed6524f5ce8961e6b8dbd25004fa9b8ac8e80ec5",
            "apache-2.0",
            "base",
            (
                "README.md",
                "config.json",
                "encoder/*",
                "model.safetensors",
                "tokenizer/*",
                "rl_agent_config.json",
            ),
        ),
    ]
}


class LicenseRefused(RuntimeError):
    pass


def hub_license(repo: str, revision: str) -> str | None:
    from huggingface_hub import HfApi

    info = HfApi().model_info(repo, revision=revision)
    card = info.card_data.to_dict() if info.card_data else {}
    lic = card.get("license")
    return lic.lower() if isinstance(lic, str) else None


def check_license(reg: Registered, observed: str | None) -> None:
    if observed is None or observed not in PERMISSIVE or observed != reg.license:
        raise LicenseRefused(
            f"{reg.repo}@{reg.revision[:8]}: license {observed!r} not permissive or "
            f"differs from recorded {reg.license!r}"
        )


def interim_meta(reg: Registered, onnx_dir: Path) -> dict:
    config = json.loads((onnx_dir / "config.json").read_text())
    id2label = {int(k): v.upper() for k, v in config["id2label"].items()}
    labels = ["injection" if id2label[i] == "INJECTION" else "clean" for i in sorted(id2label)]
    return {
        "name": reg.name,
        "version": f"{reg.name}@{reg.revision[:8]}",
        "adapter": None,
        "license": reg.license,
        "source": f"https://huggingface.co/{reg.repo}",
        "onnx": "model.onnx",
        "tokenizer": "tokenizer.json",
        "max_length": int(config.get("max_position_embeddings", 512)),
        "use_prefix": False,
        "heads": {"injection": {"output": "logits", "labels": labels}},
        "serve": ["injection"],
    }


def _settings():  # noqa: ANN202 - Settings | None
    try:
        from telltale_core.config import load_config

        return load_config()
    except Exception:  # bad config: the retry defaults (DECISIONS.md H03 Q4)
        return None


def fetch(name: str, dest: Path = DEFAULT_DEST, verify_license: bool = True) -> Path:
    from huggingface_hub import snapshot_download

    reg = REGISTRY[name]
    if verify_license:
        check_license(reg, hub_license(reg.repo, reg.revision))
    raw = dest / "hf" / name
    from telltale_core.retry import RetryPolicy, is_retryable_network, retry_call

    # H03-T02: network errors and 429/5xx retried with backoff (harness.retry_*)
    retry_call(
        lambda: snapshot_download(
            reg.repo, revision=reg.revision, allow_patterns=list(reg.patterns), local_dir=raw
        ),
        RetryPolicy.from_settings(_settings()),
        is_retryable_network,
        what=f"hf download {reg.repo}",
    )
    if reg.kind != "interim":
        return raw
    out = dest / "interim" / name
    out.mkdir(parents=True, exist_ok=True)
    for f in ("model.onnx", "tokenizer.json"):
        shutil.copy2(raw / "onnx" / f, out / f)
    shutil.copy2(raw / "LICENSE", out / "LICENSE")
    (out / "meta.json").write_text(json.dumps(interim_meta(reg, raw / "onnx"), indent=2) + "\n")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Fetch M05 third-party models (pinned, licensed)")
    ap.add_argument(
        "names", nargs="*", default=["modernbert-base", "protectai-deberta-v3-injection-v2"]
    )
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    args = ap.parse_args(argv)
    for name in args.names:
        print(f"{name}: {fetch(name, args.dest)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
