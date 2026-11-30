"""Generate one month of synthetic LLM gateway logs with injected waste patterns.

Outputs (in --out, default: this folder):
  llm_calls.jsonl     one JSON object per LLM call, sorted by timestamp   (the agent reads this)
  ground_truth.json   injected waste + oracle savings in USD              (only evals read this)

Usage:
  python data/generate.py
  python data/generate.py --seed 7 --random --out tmp/case_07
  python data/generate.py --waste chatbot=retry_storm,search-rerank=overkill_model

Waste types and how the oracle prices them
------------------------------------------
overkill_model   A short-output feature (labels / scores) runs on `frontier-xl`.
                 Waste = cost of every call on frontier-xl - cost of the same tokens on `mini-s`.
no_prompt_cache  Prompt caching is off: cached_tokens = 0 although the same system prompt
                 (same system_prompt_hash) is sent on every call.
                 Waste = system_prompt_tokens * (input price - cached input price), per call.
retry_storm      Failed requests are retried 5-8 times with no backoff (< 1 s apart).
                 Fix = max 3 attempts with backoff. Waste = cost of attempts 4, 5, 6, ...
clean            No waste. Caching on, right-sized model, at most 3 attempts with backoff.

Week 1 rule: at most one waste type per feature (see DECISIONS.md).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRICING = json.loads((HERE / "pricing.json").read_text(encoding="utf-8"))["models"]

PERIOD_START = datetime(2026, 11, 1, tzinfo=timezone.utc)
PERIOD_DAYS = 30

SMALL_MODEL = "mini-s"
OVERKILL_MODEL = "frontier-xl"
MAX_REASONABLE_ATTEMPTS = 3

# Normal (clean) behaviour of each fictional feature.
FEATURES: dict[str, dict] = {
    "chatbot": {
        "model": "standard-m", "calls": 1500, "system_prompt_tokens": 2800,
        "user_tokens": (200, 1500), "output_tokens": (100, 400), "sessions": 300,
    },
    "ticket-classifier": {
        "model": "mini-s", "calls": 2000, "system_prompt_tokens": 900,
        "user_tokens": (150, 600), "output_tokens": (1, 5), "sessions": 0,
    },
    "summarizer": {
        "model": "standard-m", "calls": 600, "system_prompt_tokens": 600,
        "user_tokens": (3000, 9000), "output_tokens": (200, 500), "sessions": 0,
    },
    "search-rerank": {
        "model": "mini-s", "calls": 1500, "system_prompt_tokens": 400,
        "user_tokens": (800, 2000), "output_tokens": (5, 20), "sessions": 0,
    },
    "code-assist": {
        "model": "frontier-xl", "calls": 400, "system_prompt_tokens": 1500,
        "user_tokens": (2000, 6000), "output_tokens": (300, 1200), "sessions": 0,
    },
}

# Which waste makes sense on which feature (overkill only applies to short-output tasks).
ALLOWED_WASTE: dict[str, set[str]] = {
    "overkill_model": {"ticket-classifier", "search-rerank"},
    "no_prompt_cache": set(FEATURES),
    "retry_storm": set(FEATURES),
}

DEFAULT_SCENARIO = {
    "chatbot": "no_prompt_cache",
    "ticket-classifier": "overkill_model",
    "summarizer": "retry_storm",
}


def call_cost(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    p = PRICING[model]
    return (
        (input_tokens - cached_tokens) * p["input"]
        + cached_tokens * p["cached_input"]
        + output_tokens * p["output"]
    ) / 1_000_000


def oracle_waste(row: dict, waste: str) -> float:
    """USD wasted by one logged call under the given waste type (0 for clean)."""
    if waste == "overkill_model":
        actual = call_cost(row["model"], row["input_tokens"], row["cached_tokens"], row["output_tokens"])
        small_cached = row["cached_tokens"]  # same caching behaviour on the small model
        right_sized = call_cost(SMALL_MODEL, row["input_tokens"], small_cached, row["output_tokens"])
        return actual - right_sized
    if waste == "no_prompt_cache":
        p = PRICING[row["model"]]
        return row["system_prompt_tokens"] * (p["input"] - p["cached_input"]) / 1_000_000
    if waste == "retry_storm":
        if row["attempt"] > MAX_REASONABLE_ATTEMPTS:
            return call_cost(row["model"], row["input_tokens"], row["cached_tokens"], row["output_tokens"])
        return 0.0
    return 0.0


def latency_ms(rng: random.Random, model: str, output_tokens: int) -> int:
    per_token = {"frontier-xl": 30, "standard-m": 15, "mini-s": 6}[model]
    return int(rng.uniform(250, 600) + output_tokens * per_token * rng.uniform(0.8, 1.2))


def generate_feature(name: str, waste: str, rng: random.Random) -> list[dict]:
    prof = FEATURES[name]
    model = OVERKILL_MODEL if waste == "overkill_model" else prof["model"]
    cache_on = waste != "no_prompt_cache"
    storm = waste == "retry_storm"
    sys_tokens = prof["system_prompt_tokens"]
    sys_hash = hashlib.sha1(f"{name}:system-prompt:v1".encode()).hexdigest()[:12]
    sessions = [f"sess_{rng.getrandbits(32):08x}" for _ in range(prof["sessions"])]

    rows: list[dict] = []
    for _ in range(prof["calls"]):
        ts = PERIOD_START + timedelta(seconds=rng.uniform(0, PERIOD_DAYS * 86400))
        input_tokens = sys_tokens + rng.randint(*prof["user_tokens"])
        session_id = rng.choice(sessions) if sessions else None

        attempts = 1
        if rng.random() < (0.15 if storm else 0.04):
            attempts = rng.randint(5, 8) if storm else rng.randint(2, MAX_REASONABLE_ATTEMPTS)

        first_id = None
        for attempt in range(1, attempts + 1):
            ok = attempt == attempts
            req_id = f"req_{rng.getrandbits(48):012x}"
            first_id = first_id or req_id
            # Timeouts are still billed: the provider finished generating after the client gave up.
            output_tokens = rng.randint(*prof["output_tokens"])
            cached = sys_tokens if cache_on else 0
            row = {
                "timestamp": ts.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                "request_id": req_id,
                "feature": name,
                "model": model,
                "session_id": session_id,
                "input_tokens": input_tokens,
                "cached_tokens": cached,
                "output_tokens": output_tokens,
                "system_prompt_tokens": sys_tokens,
                "system_prompt_hash": sys_hash,
                "status": "ok" if ok else "error",
                "error": None if ok else "timeout",
                "attempt": attempt,
                "retry_of": None if attempt == 1 else first_id,
                "latency_ms": latency_ms(rng, model, output_tokens),
            }
            row["cost_usd"] = round(call_cost(model, input_tokens, cached, output_tokens), 8)
            rows.append(row)
            # No backoff in a storm; exponential backoff otherwise.
            gap = rng.uniform(0.2, 1.0) if storm else 2 ** attempt + rng.uniform(0, 1)
            ts += timedelta(milliseconds=row["latency_ms"]) + timedelta(seconds=gap)
    return rows


def random_scenario(rng: random.Random) -> dict[str, str]:
    scenario: dict[str, str] = {}
    for name in FEATURES:
        options = ["clean"] + [w for w, feats in ALLOWED_WASTE.items() if name in feats]
        choice = rng.choice(options)
        if choice != "clean":
            scenario[name] = choice
    return scenario


def parse_waste(spec: str) -> dict[str, str]:
    scenario: dict[str, str] = {}
    for part in filter(None, (p.strip() for p in spec.split(","))):
        feature, _, waste = part.partition("=")
        if feature not in FEATURES:
            raise SystemExit(f"Unknown feature '{feature}'. Valid: {', '.join(FEATURES)}")
        if waste not in ALLOWED_WASTE:
            raise SystemExit(f"Unknown waste '{waste}'. Valid: {', '.join(ALLOWED_WASTE)}")
        if feature not in ALLOWED_WASTE[waste]:
            raise SystemExit(f"'{waste}' does not apply to '{feature}'. "
                             f"Allowed: {', '.join(sorted(ALLOWED_WASTE[waste]))}")
        scenario[feature] = waste
    return scenario


def generate(scenario: dict[str, str], seed: int, out: Path) -> dict:
    rng = random.Random(seed)
    rows: list[dict] = []
    findings = []
    for name in FEATURES:
        waste = scenario.get(name, "clean")
        feature_rows = generate_feature(name, waste, rng)
        rows.extend(feature_rows)
        if waste != "clean":
            usd = sum(oracle_waste(r, waste) for r in feature_rows)
            findings.append({"feature": name, "waste_type": waste, "waste_usd": round(usd, 2)})

    rows.sort(key=lambda r: r["timestamp"])
    out.mkdir(parents=True, exist_ok=True)
    with (out / "llm_calls.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")

    findings.sort(key=lambda f: f["waste_usd"], reverse=True)
    truth = {
        "seed": seed,
        "period": {"start": PERIOD_START.date().isoformat(), "days": PERIOD_DAYS},
        "scenario": {name: scenario.get(name, "clean") for name in FEATURES},
        "findings": findings,
        "clean_features": [n for n in FEATURES if n not in scenario],
        "total_cost_usd": round(sum(r["cost_usd"] for r in rows), 2),
        "rows": len(rows),
    }
    (out / "ground_truth.json").write_text(json.dumps(truth, indent=2) + "\n", encoding="utf-8")
    return truth


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=HERE)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--waste", help="feature=waste_type pairs, comma separated")
    group.add_argument("--random", action="store_true", help="pick a random scenario from the seed")
    args = ap.parse_args()

    if args.random:
        scenario = random_scenario(random.Random(f"scenario-{args.seed}"))
    elif args.waste is not None:
        scenario = parse_waste(args.waste)
    else:
        scenario = DEFAULT_SCENARIO

    truth = generate(scenario, args.seed, args.out)
    print(f"Wrote {truth['rows']} calls to {args.out / 'llm_calls.jsonl'}")
    print(f"Total spend: ${truth['total_cost_usd']:,.2f}")
    for name, waste in truth["scenario"].items():
        usd = next((f["waste_usd"] for f in truth["findings"] if f["feature"] == name), 0.0)
        print(f"  {name:<18} {waste:<16} waste ${usd:,.2f}")


if __name__ == "__main__":
    main()
