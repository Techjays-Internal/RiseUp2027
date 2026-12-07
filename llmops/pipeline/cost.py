"""M5: cost per request and break-even between the self-hosted model and hosted models (Bedrock; Gemini API).

Inputs (all measured or official, nothing guessed):
- stack sizes (vCPU / GB per task) of the deployed services,
- AWS Price List prices (us-east-1, on-demand; fetched 2026-12-08, see PRICES below),
- the live benchmark (results/bench-<label>.json): max sustained requests/second of the model route,
- hosted cost per request = measured tokens per request x provider prices in prices.json (results/*-test-0shot.json).

Two views of the self-hosted cost:
- full stack: model + gateway tasks, load balancer, NAT gateway, public IPv4 addresses;
- model only (marginal): the gateway, load balancer and NAT are needed anyway to call hosted models
  through one endpoint, so only the model task is the extra cost of self-hosting.

  python cost.py --bench aws-internet   # writes results/cost.md, results/cost.json and results/cost-*.png

results/cost.json is the machine-readable summary; its `self_hosted_usd_per_hour` (full stack, computed
from PRICES below, $0.189/hour for the deployed sizes) is the value to give the dashboard module's
`self_hosted_usd_per_hour` input instead of a hand-typed number.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from common import RESULTS

HERE = Path(__file__).parent
PRICES = {  # AWS Price List API, us-east-1 on-demand, retrieved 2026-12-08
    "fargate_arm_vcpu_hour": 0.03238,
    "fargate_arm_gb_hour": 0.00356,
    "alb_hour": 0.0225,
    "alb_lcu_hour": 0.008,
    "nat_hour": 0.045,
    "public_ipv4_hour": 0.005,
    "gpu_g6_xlarge_hour": 0.8048,   # third-party aggregators; EC2 G-instance quota is 0 in the sandbox
}
HOSTED = {"nova-micro": "Nova Micro", "qwen3-32b": "Qwen3-32B", "nova-pro": "Nova Pro",
          "mistral-large-3": "Mistral Large 3 (675B)", "deepseek-v3.2": "DeepSeek V3.2",
          "gemini-3.8-flash": "Gemini 3.8 Flash"}
# Quality-vs-cost chart: points whose default label would overlap a neighbour's (offset in points, alignment).
LABEL_PLACEMENT = {"Qwen3-32B": ((-8, 6), "right"), "Gemini 3.8 Flash": ((8, -26), "left")}
PROVIDER = {"gemini-3.8-flash": "Gemini API"}   # every other hosted model is called through Amazon Bedrock
COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2"]   # validated categorical order (dataviz, 7 slots)


def task_hour(vcpu: float, gb: float) -> float:
    return vcpu * PRICES["fargate_arm_vcpu_hour"] + gb * PRICES["fargate_arm_gb_hour"]


def stack_hourly(model_vcpu: float = 2, model_gb: float = 4, gateway_vcpu: float = 0.5, gateway_gb: float = 1,
                 public_ips: int = 3) -> dict[str, float]:
    """Hourly cost of the self-hosted stack, split into the model task and the parts shared with hosted routes."""
    model_h = task_hour(model_vcpu, model_gb)
    gateway_h = task_hour(gateway_vcpu, gateway_gb)
    shared_h = (gateway_h + PRICES["alb_hour"] + PRICES["alb_lcu_hour"] + PRICES["nat_hour"]
                + public_ips * PRICES["public_ipv4_hour"])
    return {"model": model_h, "gateway": gateway_h, "shared": shared_h, "full": model_h + shared_h}


SELF_HOSTED_USD_PER_HOUR = round(stack_hourly()["full"], 4)   # deployed sizes: 0.1893


def self_cost_per_1k(req_per_hour: float, capacity_per_hour: float, fixed: float, per_task: float) -> float:
    """USD per 1,000 requests at a given traffic: fixed hourly parts plus enough model tasks for the load."""
    tasks = max(1, math.ceil(req_per_hour / capacity_per_hour))
    return (fixed + tasks * per_task) / req_per_hour * 1000


def break_even_rps(per_task_hour: float, hosted_usd_per_request: float) -> float:
    """Requests/second one model task must sustain to cost the same per request as the hosted model."""
    return per_task_hour / (hosted_usd_per_request * 3600)


def hosted_cost_per_request(results: Path = RESULTS) -> dict[str, dict]:
    prices = json.loads((HERE / "prices.json").read_text())
    out = {}
    for key, label in HOSTED.items():
        r = json.loads((results / f"{key}-test-0shot.json").read_text())
        usd = (r["tokens"]["input"] * prices[key]["input"] + r["tokens"]["output"] * prices[key]["output"]) / 1e6
        out[key] = {"label": label, "provider": PROVIDER.get(key, "Bedrock"), "usd_per_request": usd / r["n"], "macro_f1": r["macro_f1"],
                    "p50_ms": r["latency_ms"]["p50"]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bench", required=True, help="benchmark label, e.g. aws-vpc")
    ap.add_argument("--route", default="finance-local")
    ap.add_argument("--model-vcpu", type=float, default=2)
    ap.add_argument("--model-gb", type=float, default=4)
    ap.add_argument("--gateway-vcpu", type=float, default=0.5)
    ap.add_argument("--gateway-gb", type=float, default=1)
    ap.add_argument("--public-ips", type=int, default=3, help="ALB (2 AZs) + NAT")
    a = ap.parse_args()

    bench = json.loads((RESULTS / f"bench-{a.bench}.json").read_text())
    levels = bench["routes"][a.route]["levels"]
    best = max(levels, key=lambda l: l["rps"])
    rps = best["rps"]
    per_hour_capacity = rps * 3600

    h = stack_hourly(a.model_vcpu, a.model_gb, a.gateway_vcpu, a.gateway_gb, a.public_ips)
    model_h, gateway_h, shared_h, full_h = h["model"], h["gateway"], h["shared"], h["full"]
    hosted = hosted_cost_per_request()
    direct = {k: v["p50_ms"] for k, v in hosted.items()}   # scoring-run p50 (laptop -> Bedrock), before gateway override
    # Hosted latency through the same gateway, one request at a time (live benchmark when available).
    for extra in (bench, *(json.loads(f.read_text()) for f in RESULTS.glob(f"bench-{a.bench}-*.json"))):
        for key in hosted:
            lv = [l for l in extra["routes"].get(key, {}).get("levels", []) if l["concurrency"] == 1]
            if lv:
                hosted[key]["p50_ms"], hosted[key]["latency_src"] = lv[0]["p50_ms"], "gateway, 1 at a time"
    ft = json.loads((RESULTS / "qwen2.5-1.5b-ft-q4-test-0shot.json").read_text())

    lines = [
        "# Week 2 cost per request and break-even (generated by llmops/pipeline/cost.py)", "",
        f"Benchmark `{a.bench}`: the model route `{a.route}` sustained **{rps:.2f} requests/s** at {best['concurrency']} in parallel "
        f"(p50 {best['p50_ms']:.0f} ms, p95 {best['p95_ms']:.0f} ms, errors {best['error_rate']:.1%}) on {a.model_vcpu:g} vCPU / {a.model_gb:g} GB (Fargate ARM).",
        "",
        "## Hourly cost of the self-hosted stack (AWS Price List, us-east-1)", "",
        "| Part | USD per hour |", "|---|---|",
        f"| Model task ({a.model_vcpu:g} vCPU, {a.model_gb:g} GB) | {model_h:.4f} |",
        f"| Gateway task ({a.gateway_vcpu:g} vCPU, {a.gateway_gb:g} GB) | {gateway_h:.4f} |",
        f"| Load balancer (hour + 1 LCU) | {PRICES['alb_hour'] + PRICES['alb_lcu_hour']:.4f} |",
        f"| NAT gateway | {PRICES['nat_hour']:.4f} |",
        f"| Public IPv4 ({a.public_ips}) | {a.public_ips * PRICES['public_ipv4_hour']:.4f} |",
        f"| **Full stack** | **{full_h:.4f}** (≈ ${full_h * 730:.0f} per month always on) |",
        f"| **Model only (marginal cost of self-hosting)** | **{model_h:.4f}** |",
        "",
        "## Cost per 1,000 requests", "",
        "Measured only: self-hosted at the measured full-load throughput; hosted = measured tokens × list price. "
        "The latency paid at each load level is in the next table.", "",
        "| Option | Macro F1 (main test) | $ per 1,000 requests (measured) |", "|---|---|---|",
    ]
    for name, fixed, per in (("Self-hosted, full stack (100% load)", shared_h, model_h), ("Self-hosted, model only (100% load)", 0.0, model_h)):
        lines.append(f"| {name} | {ft['macro_f1']:.3f} | ${self_cost_per_1k(per_hour_capacity, per_hour_capacity, fixed, per):.3f} |")
    for h in hosted.values():
        lines.append(f"| {h['label']} ({h['provider']}, 0-shot) | {h['macro_f1']:.3f} | ${h['usd_per_request'] * 1000:.4f} |")
    if "gemini-3.8-flash" in hosted:
        g = {s: json.loads((RESULTS / f"gemini-3.8-flash-{s}-0shot.json").read_text()) for s in ("test", "fiqa")}
        per = {s: g[s]["tokens"]["thinking"] / g[s]["n"] for s in g}
        lines += ["", f"Gemini 3.8 Flash thinks before answering and its thinking is billed as output: {per['test']:.0f} thinking tokens "
                  f"per item on the main test set vs {per['fiqa']:.0f} on FiQA, so its cost per request differs about 3× between the "
                  "two sets (it thought longest on political headlines, where its invalid answers also occur). Its 11 invalid answers on the main set "
                  "are explanations instead of a label; each ended normally (not cut off by the token limit) and counts as wrong, "
                  "as for every model."]
    lines += ["", "**Projection (modelled, not measured):** self-hosted cost if the task ran below full load "
              "(cost per hour ÷ requests actually served).", "",
              "| Option | At 10% load | At 50% load |", "|---|---|---|"]
    for name, fixed, per in (("Self-hosted, full stack", shared_h, model_h), ("Self-hosted, model only", 0.0, model_h)):
        row = [f"${self_cost_per_1k(per_hour_capacity * u, per_hour_capacity, fixed, per):.3f}" for u in (0.1, 0.5)]
        lines.append(f"| {name} | {' | '.join(row)} |")

    # Cost at each measured load level, with the latency paid for it (no modelling: measured rps and p95).
    lines += ["", "## Cost and latency at each measured load level (fine-tuned model, one 2-vCPU task)", "",
              "| Parallel requests | Requests/s | p50 / p95 latency (client) | $ per 1,000 (full stack) | $ per 1,000 (model only) |",
              "|---|---|---|---|---|"]
    for lv in levels:
        per_h = lv["rps"] * 3600
        lines.append(f"| {lv['concurrency']} | {lv['rps']:.2f} | {lv['p50_ms']:.0f} / {lv['p95_ms']:.0f} ms | "
                     f"${full_h / per_h * 1000:.3f} | ${model_h / per_h * 1000:.3f} |")
    lines += ["", "Lower latency costs more per request: at 1 request at a time (p95 ≈ 1.6 s) the task serves 0.85 req/s, so"
              " a latency target, not only the price, decides how many tasks to run.",
              "", f"Hosted latency, same method for all {len(hosted)} models: laptop → the provider's API directly (Bedrock; Gemini API for Gemini),"
              " 4 requests in parallel (Nova Pro 2, paced to its quota),"
              " p50 from the 500-item scoring runs: " + ", ".join(f"{h['label']} {direct[k]:.0f} ms" for k, h in hosted.items()) + ".",
              "Through the gateway (live benchmark) only Nova Micro and Qwen3-32B were load-tested (see live-benchmark-hardened.md)."]
    lines += ["", "## Break-even", "",
              "| Hosted model | Hosted $/1k | Self-hosted (model only) at full load $/1k | Cheaper | Throughput one model task would need to break even |",
              "|---|---|---|---|---|"]
    self_full = model_h / per_hour_capacity * 1000
    for h in hosted.values():
        need = break_even_rps(model_h, h["usd_per_request"])
        lines.append(f"| {h['label']} | ${h['usd_per_request'] * 1000:.4f} | ${self_full:.4f} | "
                     f"{'self-hosted' if self_full < h['usd_per_request'] * 1000 else 'hosted'} | {need:.1f} requests/s (measured {rps:.2f}) |")
    gpu_need = break_even_rps(PRICES["gpu_g6_xlarge_hour"], hosted["nova-micro"]["usd_per_request"])
    lines += ["", f"A GPU (g6.xlarge, ${PRICES['gpu_g6_xlarge_hour']}/hour) would need **{gpu_need:.0f} requests/s** sustained to match Nova Micro's price, "
              f"and {break_even_rps(PRICES['gpu_g6_xlarge_hour'], hosted['nova-pro']['usd_per_request']):.1f} requests/s to match Nova Pro's.", ""]

    # Chart 1: cost per 1,000 requests vs traffic (log-log), one line per option, direct labels.
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc", "axes.labelcolor": "#191919",
                         "xtick.color": "#666666", "ytick.color": "#666666"})
    xs = [10 * 1.25 ** i for i in range(60) if 10 * 1.25 ** i <= 1e6]
    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=150)
    series = [("Self-hosted, full stack", [self_cost_per_1k(x, per_hour_capacity, shared_h, model_h) for x in xs]),
              ("Self-hosted, model only", [self_cost_per_1k(x, per_hour_capacity, 0, model_h) for x in xs])]
    series += [(h["label"], [h["usd_per_request"] * 1000] * len(xs)) for h in hosted.values()]
    # Both self-hosted lines are one option (same colour; dashed = model only), so the hosted lines fit the 7-slot palette.
    colors = [COLORS[0], COLORS[0], *COLORS[1:]]
    if len(series) > len(colors):
        raise SystemExit(f"{len(series)} lines but {len(colors)} palette slots: fold models into fewer lines")
    for i, ((label, ys), color) in enumerate(zip(series, colors)):
        ax.plot(xs, ys, color=color, linewidth=2, label=label, linestyle="--" if i == 1 else "-")
        if i < 2:   # self-hosted lines: label at the left end, where they are far apart
            ax.annotate(label, (xs[0], ys[0]), xytext=(6, 0), textcoords="offset points", va="center", color="#191919", fontsize=8)
    # Hosted (flat) lines: label at the right end, spread apart in log space so close lines stay readable.
    hosted_lines = sorted(((math.log10(ys[-1]), label) for label, ys in series[2:]), reverse=True)
    placed: list[float] = []
    for ly, label in hosted_lines:
        y_text = min(ly, placed[-1] - 0.17) if placed else ly
        placed.append(y_text)
        ax.annotate(label, (xs[-1], 10 ** ly), xytext=(xs[-1] * 1.08, 10 ** y_text), textcoords="data",
                    va="center", color="#191919", fontsize=8,
                    arrowprops=None if abs(y_text - ly) < 0.01 else {"arrowstyle": "-", "color": "#999999", "lw": 0.6})
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Requests per hour")
    ax.set_ylabel("USD per 1,000 requests")
    ax.set_title("Cost per 1,000 requests vs traffic (CPU model scales by adding 2-vCPU tasks)", fontsize=10, color="#191919")
    ax.grid(True, which="major", color="#eeeeee", linewidth=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=3)
    fig.tight_layout(rect=(0, 0, 0.86, 1))
    fig.savefig(RESULTS / "cost-breakeven.png")
    plt.close(fig)

    # Chart 2: quality vs cost per 1,000 requests at full load.
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
    pts = [("Fine-tuned Qwen2.5-1.5B (self-hosted, full load)", self_full, ft["macro_f1"])]
    pts += [(h["label"], h["usd_per_request"] * 1000, h["macro_f1"]) for h in hosted.values()]
    if len(pts) > len(COLORS):
        raise SystemExit(f"{len(pts)} points but {len(COLORS)} palette slots")
    for (label, x, y), color in zip(pts, COLORS):
        ax.scatter([x], [y], s=70, color=color, edgecolors="white", linewidths=2, zorder=3, label=label)
        # Label above-right by default; below when another point sits close above it (avoids overlaps).
        crowded = any(o is not label and 0 < oy - y < 0.03 and abs(math.log10(ox / x)) < 0.3 for o, ox, oy in pts)
        off = (8, -14) if y > 0.84 else ((8, -26) if crowded else (8, 6))
        off, ha = LABEL_PLACEMENT.get(label, (off, "left"))
        ax.annotate(f"{label}\nF1 {y:.3f}, ${x:.3f} per 1k", (x, y), xytext=off, textcoords="offset points", fontsize=8,
                    color="#191919", ha=ha)
    ax.set_xscale("log")
    ax.set_xlabel("USD per 1,000 requests (log scale)")
    ax.set_ylabel("Macro F1 (main test set)")
    from matplotlib.ticker import FuncFormatter, NullFormatter
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"${v:g}"))
    ax.xaxis.set_minor_formatter(NullFormatter())
    ax.set_xlim(min(x for _, x, _ in pts) / 2, max(x for _, x, _ in pts) * 6)
    ax.set_ylim(min(y for *_, y in pts) - 0.02, max(y for *_, y in pts) + 0.02)
    ax.set_title("Quality vs cost per 1,000 requests", fontsize=10, color="#191919", pad=12)
    ax.grid(True, color="#eeeeee", linewidth=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    fig.tight_layout()
    fig.savefig(RESULTS / "cost-quality.png")
    plt.close(fig)

    lines += ["![Cost per 1,000 requests vs traffic](cost-breakeven.png)", "", "![Quality vs cost](cost-quality.png)", ""]
    (RESULTS / "cost.md").write_text("\n".join(lines))
    summary = {
        "generated_by": "llmops/pipeline/cost.py", "bench": a.bench, "route": a.route, "measured_rps": rps,
        "prices_usd": PRICES, "self_hosted_usd_per_hour": round(full_h, 4), "self_hosted_model_only_usd_per_hour": round(model_h, 4),
        "self_hosted_usd_per_1k_at_full_load": {"full_stack": round(full_h / per_hour_capacity * 1000, 5),
                                                "model_only": round(self_full, 5)},
        "hosted_usd_per_1k": {k: round(h["usd_per_request"] * 1000, 5) for k, h in hosted.items()},
        "break_even_rps_per_model_task": {k: round(break_even_rps(model_h, h["usd_per_request"]), 2) for k, h in hosted.items()},
    }
    (RESULTS / "cost.json").write_text(json.dumps(summary, indent=2) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
