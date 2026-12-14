"""Train the Telltale decision model (LoRA, one head per question).

    uv run --extra train python models/train/train.py --config models/train/config.yaml \
        [--set epochs=1 --set max_examples=100 --set device=cpu]

Refuses configs that reference the held-out split. See telltale_models.train.trainer.
"""

from __future__ import annotations

import argparse
import json
import sys

from ruamel.yaml import YAML

from telltale_models.train.config import load_config
from telltale_models.train.trainer import train


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default="models/train/config.yaml")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    args = ap.parse_args(argv)
    overrides = {}
    for pair in args.set:
        key, _, value = pair.partition("=")
        overrides[key] = YAML(typ="safe").load(value)
    cfg = load_config(args.config, overrides)
    run_dir = train(cfg)
    metrics = json.loads((run_dir / "metrics.json").read_text())
    for q, m in metrics["questions"].items():
        prf = f"P={m['precision']:.3f} R={m['recall']:.3f} F1={m['f1']:.3f}"
        print(f"{q:12s} {prf} t={m['threshold']}")
    print(f"run dir: {run_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
