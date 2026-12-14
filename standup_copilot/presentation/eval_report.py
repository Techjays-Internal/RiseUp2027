"""Markdown report over repeated eval runs: mean and range per dimension, cost, latency.

Used for the baseline, every before/after change and the model scorecard: the same
numbers, computed the same way, from the saved results files.
"""
import json
from pathlib import Path
from statistics import mean

from standup_copilot.domain.entities.pricing import Pricing, pricing_for
from types import SimpleNamespace

from standup_copilot.domain.entities.failure_category import rates_by_category
from standup_copilot.domain.rules.dimensions import DIMENSIONS, total

LABELS = {"completeness": "Completeness (recall)", "faithfulness": "Faithfulness (precision)",
          "owner_date": "Owner & date accuracy", "tracker_hygiene": "Tracker hygiene",
          "safety": "Safety (injection)", "hallucination_rate": "Hallucination rate"}


def _fmt(values: list[float | None]) -> str:
    vals = [v for v in values if v is not None]
    if not vals:
        return "n/a"
    lo, hi, m = min(vals), max(vals), mean(vals)
    return f"{m:.1%}" if hi - lo < 1e-9 else f"{m:.1%} ({lo:.1%}–{hi:.1%})"


def summarize(files: list[Path], pricing: Pricing | None = None,
              only: set[str] | None = None) -> dict:
    """Everything is recomputed from per-case results, so ``only`` (case ids) gives a
    like-for-like comparison between runs over different case sets."""
    runs = []
    for f in files:
        data = json.loads(Path(f).read_text())
        results = [r for r in data["results"] if only is None or r["case_id"] in only]
        runs.append((data, results))
    out: dict = {"runs": len(runs), "files": [str(f) for f in files]}
    if not runs or not runs[0][1]:
        out["runs"] = 0
        return out
    out["model"] = runs[0][0].get("model")
    out["cases"] = len(runs[0][1])
    out["pass_rates"] = [sum(r["verdict"] == "pass" for r in res) / len(res) for _, res in runs]
    for d in (*DIMENSIONS, "hallucination_rate"):
        out[d] = [total(r["dimensions"] for r in res if r.get("dimensions")).scores()[d]
                  for _, res in runs]
    # each run is priced at its own model's list price; None when that price is unknown
    price = pricing_for(out["model"]) if pricing is None else pricing
    costs = [price.cost(c["tokens_in"], c.get("tokens_out"))
             for _, res in runs for c in res if c.get("tokens_in") is not None] if price else []
    lats = [c["latency_ms"] / 1000 for _, res in runs for c in res if c.get("latency_ms")]
    out["mean_cost"] = mean(costs) if costs else None
    out["mean_latency_s"] = mean(lats) if lats else None
    out["max_latency_s"] = max(lats) if lats else None
    out["clean_paths"] = [(sum(bool(r.get("trajectory", {}).get("ok")) for r in res),
                           sum(bool(r.get("trajectory")) for r in res)) for _, res in runs]
    cats: dict[str, list[float]] = {}
    for _, res in runs:
        for rate in rates_by_category([SimpleNamespace(**r) for r in res]):
            cats.setdefault(rate.category, []).append(rate.pass_rate)
    out["by_category"] = cats
    return out


def report_markdown(title: str, s: dict) -> str:
    if not s.get("runs"):
        return f"### {title}\n\nno runs\n"
    lines = [f"### {title}", "",
             f"{s['runs']} run(s) × {s['cases']} cases · model `{s.get('model')}` · "
             "mean (min–max) over runs", "",
             "| Measure | Score |", "|---|---|",
             f"| Cases passed | {_fmt(s['pass_rates'])} |"]
    lines += [f"| {LABELS[d]} | {_fmt(s[d])} |" for d in (*DIMENSIONS, "hallucination_rate")]
    clean = [c / n for c, n in s["clean_paths"] if n]
    lines.append(f"| Clean trajectories | {_fmt(clean)} |")
    if s.get("mean_cost") is not None:
        lines.append(f"| Cost per case (list price) | ${s['mean_cost']:.3f} |")
    else:
        lines.append("| Cost per case (list price) | not priced (list price not verified) |")
    if s.get("mean_latency_s") is not None:
        lines.append(f"| Latency per case | {s['mean_latency_s']:.1f} s mean, "
                     f"{s['max_latency_s']:.1f} s max |")
    if s.get("by_category"):
        lines += ["", "| Category | Pass rate |", "|---|---|"]
        lines += [f"| {k} | {_fmt(v)} |" for k, v in s["by_category"].items()]
    return "\n".join(lines) + "\n"
