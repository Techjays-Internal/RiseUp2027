"""Week 2 Thursday: cost per request, method written down (not just a number).

Self-hosted cost method
------------------------
We have no real BOS cloud bill to read, so self-hosted cost is *modeled*:
  cost_per_request = reference_instance_hourly_price / (throughput_req_per_s * 3600)
i.e. a reference cloud CPU instance's hourly price, amortized across however
many requests our own measured load test (benchmark/load_test.py) showed that
model can actually serve in an hour at the tested concurrency. This ties cost
to *our own measured throughput*, not a guess.

Reference instance: AWS EC2 t4g.medium (small Graviton/ARM, roughly in the
class BOS could realistically run a 0.5B CPU model on), on-demand price
verified via https://instances.vantage.sh/aws/ec2/t4g.medium on 2026-12-11:
$0.034/hour. This is a stand-in reference price, not BOS's actual bill --
flagged as a test limitation in WRITEUP.md.

Hosted cost method
------------------
Gemini 2.5 Flash-Lite published pricing, verified via
https://aistudio.google.com/docs/pricing on 2026-12-11:
  input:  $0.10 / 1M tokens
  output: $0.40 / 1M tokens
cost_per_request = (avg_prompt_tokens / 1e6 * input_price)
                  + (avg_completion_tokens / 1e6 * output_price)

We have no GEMINI_API_KEY this session (see DECISIONS.md), so there is no
real hosted token count to use. We use the average prompt/completion token
counts *our own load test measured* for the same prompts against the
fine-tuned model as the best available stand-in, and label this clearly.
If finetuning/output/hosted_eval.json exists (evaluate.py made a real Gemini
call), we use its real measured token counts and latency instead, and the
output below is relabeled "measured" automatically -- no code change needed.
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
ROOT = HERE.parent
RESULTS_DIR = HERE / "results"
HOSTED_EVAL_PATH = ROOT / "finetuning" / "output" / "hosted_eval.json"
EVIDENCE_DIR = ROOT / "evidence"

AWS_REFERENCE_INSTANCE = "t4g.medium"
AWS_HOURLY_PRICE_USD = 0.034
AWS_PRICE_SOURCE = "https://instances.vantage.sh/aws/ec2/t4g.medium"
AWS_PRICE_VERIFIED_ON = "2026-12-11"

GEMINI_MODEL = "gemini-2.5-flash-lite"
GEMINI_INPUT_PRICE_PER_1M = 0.10
GEMINI_OUTPUT_PRICE_PER_1M = 0.40
GEMINI_PRICE_SOURCE = "https://aistudio.google.com/docs/pricing"
GEMINI_PRICE_VERIFIED_ON = "2026-12-11"


def load_load_test(model_key: str) -> dict | None:
    path = RESULTS_DIR / f"load_test_{model_key}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def self_hosted_cost(load_test: dict) -> dict:
    throughput = load_test["throughput_req_per_s"]
    cost = AWS_HOURLY_PRICE_USD / (throughput * 3600) if throughput > 0 else None
    return {
        "reference_instance": AWS_REFERENCE_INSTANCE,
        "reference_hourly_price_usd": AWS_HOURLY_PRICE_USD,
        "price_source": AWS_PRICE_SOURCE,
        "price_verified_on": AWS_PRICE_VERIFIED_ON,
        "measured_throughput_req_per_s": throughput,
        "cost_per_request_usd": cost,
        "note": "modeled: reference instance price amortized over our own measured throughput, not a real BOS bill",
    }


def hosted_cost() -> dict:
    if HOSTED_EVAL_PATH.exists():
        hosted = json.loads(HOSTED_EVAL_PATH.read_text())
        avg_prompt = hosted["avg_prompt_tokens"]
        avg_completion = hosted["avg_completion_tokens"]
        token_source = "measured (real Gemini call -- see finetuning/output/hosted_eval.json)"
        latency_status = f"measured: p50={hosted.get('latency_p50_s')}s p95={hosted.get('latency_p95_s')}s"
    else:
        ft_load_test = load_load_test("bos-finetuned-finance-v1")
        if ft_load_test is None:
            raise SystemExit(
                "No finetuning/output/hosted_eval.json and no "
                "benchmark/results/load_test_bos-finetuned-finance-v1.json either -- "
                "run load_test.py for the fine-tuned model first."
            )
        avg_prompt = ft_load_test["avg_prompt_tokens"]
        avg_completion = ft_load_test["avg_completion_tokens"]
        token_source = "estimated: no GEMINI_API_KEY this session, so we reuse our own load test's average token counts for the same prompts"
        latency_status = "not measured (no GEMINI_API_KEY this session)"

    cost = (avg_prompt / 1_000_000 * GEMINI_INPUT_PRICE_PER_1M) + (
        avg_completion / 1_000_000 * GEMINI_OUTPUT_PRICE_PER_1M
    )
    return {
        "model": GEMINI_MODEL,
        "input_price_per_1m_tokens_usd": GEMINI_INPUT_PRICE_PER_1M,
        "output_price_per_1m_tokens_usd": GEMINI_OUTPUT_PRICE_PER_1M,
        "price_source": GEMINI_PRICE_SOURCE,
        "price_verified_on": GEMINI_PRICE_VERIFIED_ON,
        "avg_prompt_tokens": avg_prompt,
        "avg_completion_tokens": avg_completion,
        "token_count_source": token_source,
        "latency_status": latency_status,
        "cost_per_request_usd": cost,
    }


def main() -> None:
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    result = {"self_hosted": {}, "hosted": hosted_cost()}

    for model_key in ["bos-base-qwen", "bos-finetuned-finance-v1"]:
        lt = load_load_test(model_key)
        if lt is not None:
            result["self_hosted"][model_key] = self_hosted_cost(lt)

    out_path = RESULTS_DIR / "cost_results.json"
    out_path.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))

    lines = ["# Cost per request\n"]
    lines.append("| Model | Cost / request (USD) | Method | Status |")
    lines.append("|---|---|---|---|")
    for key, v in result["self_hosted"].items():
        lines.append(f"| {key} (self-hosted) | ${v['cost_per_request_usd']:.8f} | amortized reference-instance price / measured throughput | measured throughput |")
    h = result["hosted"]
    lines.append(f"| {h['model']} (hosted) | ${h['cost_per_request_usd']:.8f} | published per-token pricing x avg tokens | {h['latency_status']} |")
    (EVIDENCE_DIR / "cost_table.md").write_text("\n".join(lines) + "\n")
    print(f"\nWrote {out_path} and evidence/cost_table.md")


if __name__ == "__main__":
    main()
