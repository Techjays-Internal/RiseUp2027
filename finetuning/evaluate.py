"""Week 2 Thursday: run base, fine-tuned, and (if possible) hosted models on
the SAME held-out set, and score them the same way.

Base and fine-tuned models are called through the real gateway
(http://localhost:4000) -- the same path "the Brain" would use -- not loaded
directly in this process. Bring the stack up first:
  ./serving/scripts/up.sh

Hosted (Gemini): only called if GEMINI_API_KEY is set in .env. Without a key
(the case this session -- see DECISIONS.md), hosted quality/latency are
written as "not measured", never invented, and benchmark/cost_model.py falls
back to published pricing for the cost side of the comparison.
"""

import json
import os
import random
import statistics
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import yaml

HERE = Path(__file__).parent
ROOT = HERE.parent
HELDOUT_PATH = HERE / "data" / "held_out.jsonl"
CONFIG_PATH = HERE / "config.yaml"
OUTPUT_DIR = HERE / "output"
RESULTS_PATH = OUTPUT_DIR / "eval_results.json"
HOSTED_EVAL_PATH = OUTPUT_DIR / "hosted_eval.json"
EVIDENCE_DIR = ROOT / "evidence"
GATEWAY_URL = "http://localhost:4000/v1/chat/completions"

LABELS = ["negative", "neutral", "positive"]


def load_env() -> dict:
    env = {}
    env_path = ROOT / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k] = v
    return env


def stratified_sample(rows: list[dict], n: int, seed: int) -> list[dict]:
    rng = random.Random(seed)
    by_label: dict[str, list[dict]] = {}
    for r in rows:
        by_label.setdefault(r["label"], []).append(r)
    for group in by_label.values():
        rng.shuffle(group)
    per_label = max(1, n // len(by_label))
    sample = []
    for group in by_label.values():
        sample.extend(group[:per_label])
    rng.shuffle(sample)
    return sample[:n]


def parse_label(text: str) -> str | None:
    text = text.strip().lower()
    for label in LABELS:
        if label in text:
            return label
    return None


def call_gateway(model: str, prompt: str, api_key: str) -> dict:
    body = json.dumps(
        {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 8, "temperature": 0}
    ).encode()
    req = Request(
        GATEWAY_URL,
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    t0 = time.perf_counter()
    with urlopen(req, timeout=60) as resp:
        payload = json.loads(resp.read())
    latency = time.perf_counter() - t0
    text = payload["choices"][0]["message"]["content"]
    usage = payload.get("usage", {})
    return {"text": text, "latency_s": latency, "usage": usage}


def eval_via_gateway(model: str, examples: list[dict], prompt_template: str, api_key: str) -> dict:
    correct = 0
    latencies = []
    predictions = []
    for ex in examples:
        prompt = prompt_template.format(sentence=ex["sentence"])
        try:
            result = call_gateway(model, prompt, api_key)
        except (HTTPError, URLError, TimeoutError) as e:
            predictions.append({"sentence": ex["sentence"], "gold": ex["label"], "pred": None, "error": str(e)})
            continue
        pred = parse_label(result["text"])
        predictions.append({"sentence": ex["sentence"], "gold": ex["label"], "pred": pred, "raw": result["text"]})
        latencies.append(result["latency_s"])
        if pred == ex["label"]:
            correct += 1

    return {
        "model": model,
        "n_examples": len(examples),
        "accuracy": correct / len(examples) if examples else 0,
        "latency_p50_s": statistics.median(latencies) if latencies else None,
        "latency_mean_s": statistics.mean(latencies) if latencies else None,
        "predictions_sample": predictions[:10],
    }


# Safety caps for the hosted (paid-API) path specifically -- separate from
# max_eval_examples so a config change to the local eval size can never
# silently change how many billable calls we make. Free-tier Gemini keys
# error (429) rather than bill past quota, but we rate-limit anyway so a
# real run doesn't just hammer into that wall, and we cap total calls so a
# bug can't loop and run up usage unbounded.
MAX_GEMINI_CALLS = 25
GEMINI_MIN_SECONDS_BETWEEN_CALLS = 4.5  # well under the free tier's ~15 req/min
GEMINI_MAX_RETRIES_ON_RATE_LIMIT = 2


def eval_via_gemini(examples: list[dict], prompt_template: str, api_key: str) -> dict:
    import google.generativeai as genai

    genai.configure(api_key=api_key)
    model = genai.GenerativeModel("gemini-2.5-flash-lite")

    if len(examples) > MAX_GEMINI_CALLS:
        print(f"Capping hosted eval at {MAX_GEMINI_CALLS} calls (of {len(examples)} available) -- see MAX_GEMINI_CALLS in evaluate.py")
        examples = examples[:MAX_GEMINI_CALLS]

    correct = 0
    latencies = []
    prompt_tokens, completion_tokens = [], []
    skipped = 0
    for i, ex in enumerate(examples):
        if i > 0:
            time.sleep(GEMINI_MIN_SECONDS_BETWEEN_CALLS)

        prompt = prompt_template.format(sentence=ex["sentence"])
        resp = None
        for attempt in range(GEMINI_MAX_RETRIES_ON_RATE_LIMIT + 1):
            t0 = time.perf_counter()
            try:
                resp = model.generate_content(prompt, generation_config={"max_output_tokens": 8, "temperature": 0})
                latencies.append(time.perf_counter() - t0)
                break
            except Exception as e:
                if "429" in str(e) or "ResourceExhausted" in type(e).__name__:
                    backoff = GEMINI_MIN_SECONDS_BETWEEN_CALLS * (2 ** (attempt + 1))
                    print(f"  rate limited (attempt {attempt + 1}), backing off {backoff:.0f}s")
                    time.sleep(backoff)
                    continue
                print(f"  call {i} failed (non-rate-limit error): {e}")
                break

        if resp is None:
            skipped += 1
            continue

        pred = parse_label(resp.text or "")
        if pred == ex["label"]:
            correct += 1
        usage = getattr(resp, "usage_metadata", None)
        if usage:
            prompt_tokens.append(usage.prompt_token_count)
            completion_tokens.append(usage.candidates_token_count)

    n_scored = len(examples) - skipped
    if skipped:
        print(f"  {skipped}/{len(examples)} calls skipped after retries (rate limit or error) -- scored on the remaining {n_scored}")

    latencies_sorted = sorted(latencies)
    p95_idx = min(len(latencies_sorted) - 1, int(round(0.95 * (len(latencies_sorted) - 1))))
    return {
        "model": "gemini-2.5-flash-lite",
        "n_examples": n_scored,
        "n_requested": len(examples),
        "n_skipped": skipped,
        "accuracy": correct / n_scored if n_scored else 0,
        "latency_p50_s": statistics.median(latencies) if latencies else None,
        "latency_p95_s": latencies_sorted[p95_idx] if latencies_sorted else None,
        "avg_prompt_tokens": statistics.mean(prompt_tokens) if prompt_tokens else None,
        "avg_completion_tokens": statistics.mean(completion_tokens) if completion_tokens else None,
        "measured_at_unix": time.time(),
    }


def main() -> None:
    env = load_env()
    api_key = env.get("LITELLM_MASTER_KEY")
    if not api_key:
        raise SystemExit("LITELLM_MASTER_KEY not found in .env -- copy .env.example to .env first")

    cfg = yaml.safe_load(CONFIG_PATH.read_text())
    rows = [json.loads(line) for line in HELDOUT_PATH.open() if line.strip()]
    examples = stratified_sample(rows, cfg["max_eval_examples"], cfg["seed"])
    print(f"Evaluating on {len(examples)} held-out examples (stratified sample)")

    print("\n== base model (bos-base-qwen, via gateway) ==")
    base_result = eval_via_gateway("bos-base-qwen", examples, cfg["prompt_template"], api_key)
    print(f"accuracy={base_result['accuracy']:.3f}")

    print("\n== fine-tuned model (bos-finetuned-finance-v1, via gateway) ==")
    finetuned_result = eval_via_gateway("bos-finetuned-finance-v1", examples, cfg["prompt_template"], api_key)
    print(f"accuracy={finetuned_result['accuracy']:.3f}")

    gemini_key = env.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        print("\n== hosted model (Gemini, real call -- GEMINI_API_KEY present) ==")
        hosted_result = eval_via_gemini(examples, cfg["prompt_template"], gemini_key)
        print(f"accuracy={hosted_result['accuracy']:.3f}")
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        HOSTED_EVAL_PATH.write_text(json.dumps(hosted_result, indent=2))
    else:
        print("\n== hosted model (Gemini) == SKIPPED: no GEMINI_API_KEY in .env")
        hosted_result = {
            "model": "gemini-2.5-flash-lite",
            "accuracy": None,
            "latency_p50_s": None,
            "latency_p95_s": None,
            "status": "not measured (no GEMINI_API_KEY this session) -- see DECISIONS.md",
        }

    results = {"base": base_result, "fine_tuned": finetuned_result, "hosted": hosted_result}
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_PATH.write_text(json.dumps(results, indent=2))

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    lines = ["# Base vs fine-tuned vs hosted -- held-out accuracy\n"]
    lines.append("| Model | Accuracy | Latency p50 (s) | Status |")
    lines.append("|---|---|---|---|")
    lines.append(f"| Base (Qwen2.5-0.5B-Instruct) | {base_result['accuracy']:.3f} | {base_result['latency_p50_s']:.3f} | measured |")
    lines.append(f"| Fine-tuned (+ LoRA, Financial PhraseBank) | {finetuned_result['accuracy']:.3f} | {finetuned_result['latency_p50_s']:.3f} | measured |")
    if hosted_result.get("accuracy") is not None:
        lines.append(f"| Hosted (Gemini 2.5 Flash-Lite) | {hosted_result['accuracy']:.3f} | {hosted_result['latency_p50_s']:.3f} | measured |")
    else:
        lines.append("| Hosted (Gemini 2.5 Flash-Lite) | not measured | not measured | no GEMINI_API_KEY this session |")
    (EVIDENCE_DIR / "eval_table.md").write_text("\n".join(lines) + "\n")

    print(f"\nWrote {RESULTS_PATH} and evidence/eval_table.md")


if __name__ == "__main__":
    main()
