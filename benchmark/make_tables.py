"""Week 2 Thursday: "commit the raw results and the script that turns them
into your tables" -- this is that script. Combines eval_results.json,
load_test_*.json, and cost_results.json into one evidence bundle.
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).parent.parent
EVAL_PATH = ROOT / "finetuning" / "output" / "eval_results.json"
RESULTS_DIR = ROOT / "benchmark" / "results"
COST_PATH = RESULTS_DIR / "cost_results.json"
EVIDENCE_DIR = ROOT / "evidence"


def load(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def main() -> None:
    eval_results = load(EVAL_PATH) or {}
    cost_results = load(COST_PATH) or {}
    load_tests = {
        "bos-base-qwen": load(RESULTS_DIR / "load_test_bos-base-qwen.json"),
        "bos-finetuned-finance-v1": load(RESULTS_DIR / "load_test_bos-finetuned-finance-v1.json"),
    }

    rows = []

    base_eval = eval_results.get("base", {})
    base_cost = cost_results.get("self_hosted", {}).get("bos-base-qwen", {})
    base_load = load_tests["bos-base-qwen"] or {}
    rows.append(
        {
            "model": "base (Qwen2.5-0.5B-Instruct, self-hosted)",
            "accuracy": base_eval.get("accuracy"),
            "latency_p50_s": base_load.get("latency_p50_s", base_eval.get("latency_p50_s")),
            "latency_p95_s": base_load.get("latency_p95_s"),
            "throughput_req_per_s": base_load.get("throughput_req_per_s"),
            "cost_per_request_usd": base_cost.get("cost_per_request_usd"),
            "status": "measured",
        }
    )

    ft_eval = eval_results.get("fine_tuned", {})
    ft_cost = cost_results.get("self_hosted", {}).get("bos-finetuned-finance-v1", {})
    ft_load = load_tests["bos-finetuned-finance-v1"] or {}
    rows.append(
        {
            "model": "fine-tuned (+LoRA, Financial PhraseBank, self-hosted)",
            "accuracy": ft_eval.get("accuracy"),
            "latency_p50_s": ft_load.get("latency_p50_s", ft_eval.get("latency_p50_s")),
            "latency_p95_s": ft_load.get("latency_p95_s"),
            "throughput_req_per_s": ft_load.get("throughput_req_per_s"),
            "cost_per_request_usd": ft_cost.get("cost_per_request_usd"),
            "status": "measured",
        }
    )

    hosted_eval = eval_results.get("hosted", {})
    hosted_cost = cost_results.get("hosted", {})
    hosted_measured = hosted_eval.get("accuracy") is not None
    rows.append(
        {
            "model": f"hosted ({hosted_cost.get('model', 'gemini-2.5-flash-lite')})",
            "accuracy": hosted_eval.get("accuracy"),
            "latency_p50_s": hosted_eval.get("latency_p50_s"),
            "latency_p95_s": hosted_eval.get("latency_p95_s"),
            "throughput_req_per_s": None,
            "cost_per_request_usd": hosted_cost.get("cost_per_request_usd"),
            "status": "measured" if hosted_measured else "quality/latency not measured (no API key); cost from published pricing",
        }
    )

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    (EVIDENCE_DIR / "benchmark_results.json").write_text(json.dumps(rows, indent=2))

    with (EVIDENCE_DIR / "benchmark_results.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    lines = ["# Week 2 benchmark summary\n", "| Model | Accuracy | p50 latency (s) | p95 latency (s) | Throughput (req/s) | Cost/request (USD) | Status |", "|---|---|---|---|---|---|---|"]
    def fmt(key: str, v) -> str:
        if v is None:
            return "-"
        if key == "cost_per_request_usd":
            return f"${v:.8f}"
        if isinstance(v, float):
            return f"{v:.4f}"
        return str(v)

    for r in rows:
        lines.append(
            "| {model} | {accuracy} | {latency_p50_s} | {latency_p95_s} | {throughput_req_per_s} | {cost_per_request_usd} | {status} |".format(
                **{k: fmt(k, v) for k, v in r.items()}
            )
        )
    (EVIDENCE_DIR / "benchmark_summary.md").write_text("\n".join(lines) + "\n")

    print("\n".join(lines))
    print("\nWrote evidence/benchmark_results.json, .csv, and benchmark_summary.md")


if __name__ == "__main__":
    main()
