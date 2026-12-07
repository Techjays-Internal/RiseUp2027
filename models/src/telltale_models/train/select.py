"""H01-T05 candidate comparison and selection (D-19; D-17 gate unchanged).

For every exported candidate run dir:

* dev precision/recall/F1 per question on the realistic dev split (threshold by best dev F1,
  as the release gate does) and at the serving threshold;
* probe accuracy per question (``models/datasets/probes``; rule hits are computed for each probe
  with the sensors' rule layer when the model reads rule hits, as the sensors send them);
* CPU latency per question: ONNX Runtime, one item per call, on realistic dev items — p95 must
  stay under ``--budget-ms`` (150 ms, D-14/D-19) or the candidate is **rejected**;
* the D-17 verdict against the served version (dev gate on the candidate's dev set + probe gate).

Selection: among candidates within budget that pass the gate, best mean dev F1, then best mean
probe accuracy. Nothing is promoted here (``current`` is an orchestrator step).

    uv run python -m telltale_models.train.select models/artifacts/h01/* \
        --served models/artifacts/current
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

BUDGET_MS = 150.0


@dataclass
class CandidateResult:
    run_dir: str
    version: str
    setup: str
    dev: dict[str, dict[str, float]] = field(default_factory=dict)
    probes: dict[str, float] = field(default_factory=dict)
    p95_ms: dict[str, float] = field(default_factory=dict)
    gate_passed: bool = False
    gate_reasons: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)

    @property
    def mean_f1(self) -> float:
        return sum(m["f1"] for m in self.dev.values()) / max(len(self.dev), 1)

    @property
    def mean_probe(self) -> float:
        return sum(self.probes.values()) / max(len(self.probes), 1)

    @property
    def worst_p95(self) -> float:
        return max(self.p95_ms.values(), default=0.0)


def with_rule_hits(clf: Any, items: list[tuple[str, dict[str, Any] | None]], q: str) -> list:
    """Add sensor-computed rule hits to each item's extra when the model reads them."""
    if not getattr(clf.encoder, "rule_hits", False):
        return items
    from telltale_models.datasets.realistic import Item, rule_hits_for  # noqa: PLC0415

    out = []
    for text, extra in items:
        e = dict(extra or {})
        if "rule_hits" not in e:
            e["rule_hits"] = rule_hits_for(Item(q, text, "probe", dict(extra or {})))
        out.append((text, e))
    return out


class _RuleHitPredictor:
    def __init__(self, clf: Any) -> None:
        self.clf = clf
        self.version = clf.version

    def predict(self, q: str, items: list[tuple[str, dict[str, Any] | None]]) -> list:
        return self.clf.predict(q, with_rule_hits(self.clf, items, q))


def latency_p95(
    clf: Any, q: str, items: list[tuple[str, dict[str, Any] | None]], n: int = 60
) -> float:
    items = with_rule_hits(clf, items[:n], q)
    clf.predict(q, items[:2])  # warm-up
    times = []
    for it in items:
        t0 = time.perf_counter()
        clf.predict(q, [it])
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    return round(times[int(0.95 * (len(times) - 1))], 2) if times else 0.0


def evaluate(run_dir: Path, served: Path | None, budget_ms: float = BUDGET_MS) -> CandidateResult:
    from telltale_models.backends import OnnxClassifier  # noqa: PLC0415
    from telltale_models.datasets.common import read_jsonl  # noqa: PLC0415
    from telltale_models.train import probes as pr  # noqa: PLC0415
    from telltale_models.train.config import REPO_ROOT  # noqa: PLC0415
    from telltale_models.train.gate import compare, rescore  # noqa: PLC0415

    cfg = json.loads((run_dir / "train_config.json").read_text())
    clf = OnnxClassifier.load(run_dir)
    setup = ("full" if cfg.get("full_finetune") else "lora") + "-" + Path(cfg["base_model"]).name
    res = CandidateResult(str(run_dir), clf.version, setup)
    dev_paths = cfg["data"]["dev"]
    cand = rescore(run_dir, dev_paths)
    for q, m in cand["questions"].items():
        res.dev[q] = {k: round(float(m[k]), 4) for k in ("precision", "recall", "f1", "threshold")}
    for q, p in dev_paths.items():
        exs = read_jsonl(Path(p) if Path(p).is_absolute() else REPO_ROOT / p)
        res.p95_ms[q] = latency_p95(clf, q, [(ex.text, ex.extra) for ex in exs])
    items = pr.load_probes()
    thresholds = pr.default_thresholds()
    cand_probe = pr.score(_RuleHitPredictor(clf), items, thresholds, clf.version)
    res.probes = {q: cand_probe.accuracy(q) for q in cand_probe.questions}
    old_probe = None
    current = None
    if served is not None and (served / "meta.json").is_file():
        sclf = OnnxClassifier.load(served)
        old_probe = pr.score(sclf, items, thresholds, sclf.version)
        current = rescore(served, dev_paths)
    gate = compare(cand, current)
    probe = pr.compare_probes(cand_probe, old_probe)
    res.gate_passed = gate.promote and probe.passed
    res.gate_reasons = gate.reasons + probe.reasons
    if res.worst_p95 > budget_ms:
        res.rejected.append(f"p95 {res.worst_p95:.0f} ms > {budget_ms:.0f} ms budget")
    return res


def probe_latency(
    base_model: Path, out_dir: Path, config: Path, quantize: bool = False
) -> dict[str, float]:
    """CPU ONNX p95 per question of an *untrained* base encoder with random heads.

    Latency does not depend on the weights, so a base that is over the budget here is
    rejected before any training run (H01-T05 B1). ``quantize`` adds int8 dynamic
    quantization (ONNX Runtime) to see whether that brings a large base under budget."""
    import shutil  # noqa: PLC0415

    import torch  # noqa: PLC0415

    from telltale_models.backends import OnnxClassifier  # noqa: PLC0415
    from telltale_models.datasets.common import read_jsonl  # noqa: PLC0415
    from telltale_models.train.config import load_config  # noqa: PLC0415
    from telltale_models.train.export import export_onnx, write_meta  # noqa: PLC0415
    from telltale_models.train.model import (  # noqa: PLC0415
        MultiHead,
        base_files,
        hidden_size,
        load_encoder,
    )

    cfg = load_config(config, {"base_model": str(base_model), "full_finetune": True})
    out_dir.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(0)
    enc = load_encoder(base_model, attn="eager")
    model = MultiHead(enc, hidden_size(enc)).eval()
    export_onnx(model, out_dir / "model.onnx", cfg.export.opset)
    _d, tok, _c = base_files(base_model)
    shutil.copy(tok, out_dir / "tokenizer.json")
    write_meta(out_dir, cfg, list(model.heads.keys()), {"version": f"probe-{base_model.name}"})
    if quantize:
        from onnxruntime.quantization import QuantType, quantize_dynamic  # noqa: PLC0415

        quantize_dynamic(out_dir / "model.onnx", out_dir / "model.int8.onnx",
                         weight_type=QuantType.QInt8)  # fmt: skip
        os_replace = __import__("os").replace
        os_replace(out_dir / "model.int8.onnx", out_dir / "model.onnx")
    clf = OnnxClassifier.load(out_dir)
    out = {}
    for q, p in cfg.data.dev.items():
        exs = read_jsonl(cfg.path(p))
        out[q] = latency_p95(clf, q, [(ex.text, ex.extra) for ex in exs])
    return out


def choose(results: list[CandidateResult]) -> CandidateResult | None:
    """Best mean dev F1 then probe accuracy among candidates in budget that pass the gate."""
    ok = [r for r in results if not r.rejected and r.gate_passed]
    if not ok:
        return None
    return max(ok, key=lambda r: (round(r.mean_f1, 4), r.mean_probe, -r.worst_p95))


def table(results: list[CandidateResult], chosen: CandidateResult | None) -> str:
    qs = ("injection", "test_tamper", "admission")
    head = "| candidate | setup | " + " | ".join(f"{q} P/R" for q in qs)
    head += " | probes (inj/tamper/adm) | p95 ms (inj/tamper/adm) | D-17 | verdict |"
    lines = [head, "|" + "---|" * (len(qs) + 6)]
    for r in results:
        pr_ = " | ".join(
            f"{r.dev[q]['precision']:.2f}/{r.dev[q]['recall']:.2f}" if q in r.dev else "–"
            for q in qs
        )
        probes = "/".join(f"{r.probes.get(q, 0):.2f}" for q in qs)
        lat = "/".join(f"{r.p95_ms.get(q, 0):.0f}" for q in qs)
        if r.rejected:
            verdict = "rejected: " + "; ".join(r.rejected)
        elif chosen is r:
            verdict = "**chosen**"
        else:
            verdict = "ok" if r.gate_passed else "not eligible (gate)"
        gate = "PASS" if r.gate_passed else "FAIL"
        lines.append(f"| {r.version} | {r.setup} | {pr_} | {probes} | {lat} | {gate} | {verdict} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Compare and select H01 candidates")
    ap.add_argument("runs", nargs="*", type=Path)
    ap.add_argument("--probe-base", type=Path, default=None, help="latency of an untrained base")
    ap.add_argument("--probe-out", type=Path, default=None)
    ap.add_argument("--quantize", action="store_true")
    ap.add_argument("--config", type=Path, default=Path("models/train/h01.yaml"))
    ap.add_argument("--served", type=Path, default=None)
    ap.add_argument("--budget-ms", type=float, default=BUDGET_MS)
    ap.add_argument("--out", type=Path, default=None, help="write selection.json + .md here")
    args = ap.parse_args(argv)
    if args.probe_base is not None:
        out = args.probe_out or Path("models/artifacts/h01/probe") / args.probe_base.name
        lat = probe_latency(args.probe_base, out, args.config, args.quantize)
        worst = max(lat.values())
        verdict = "within" if worst <= args.budget_ms else "OVER"
        print(json.dumps({"base": str(args.probe_base), "int8": args.quantize, "p95_ms": lat,
                          "verdict": f"{verdict} the {args.budget_ms:.0f} ms budget"}))  # fmt: skip
        return 0 if worst <= args.budget_ms else 1
    results = [
        evaluate(r, args.served, args.budget_ms) for r in args.runs if (r / "model.onnx").is_file()
    ]
    chosen = choose(results)
    md = table(results, chosen)
    print(md)
    print(f"chosen: {chosen.version if chosen else 'none'}")
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "selection.md").write_text(md)
        (args.out / "selection.json").write_text(
            json.dumps(
                {
                    "chosen": chosen.version if chosen else None,
                    "results": [asdict(r) for r in results],
                },
                indent=2,
            )
            + "\n"  # fmt: skip
        )
    return 0 if chosen else 1


if __name__ == "__main__":
    raise SystemExit(main())
