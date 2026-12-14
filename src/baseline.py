"""No-tools baseline: one model call, no solver, same scenario.

This exists to try to kill the project. If a single call matches the agent, the
agent is not justified and that goes in DECISIONS.md rather than being quietly
dropped. Everything the agent could fetch with get_scenario_data is inlined
here, so the only thing withheld is the solver.

    python src/baseline.py S001
"""
import argparse, json, os, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from openai import OpenAI  # noqa: E402

import pricing  # noqa: E402
from solver import load_scenario  # noqa: E402
from tools import CONSTRAINT_SCHEMA_DOC  # noqa: E402

SYSTEM = f"""You are a hotel revenue operations assistant.

Translate the revenue manager's prose business rules into a formal constraint
set, and judge whether that set can be satisfied at all.

{CONSTRAINT_SCHEMA_DOC}

Capture every stated rule and invent none. If a rule is ambiguous, take the
literal reading.

Reply with one JSON object and nothing else:
{{"constraints": [...], "feasible": true|false, "notes": "<brief>"}}"""


def run(scenario_id, model=None):
    sc = load_scenario(scenario_id)
    client = OpenAI(
        base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
        api_key=os.getenv("OPENAI_API_KEY", "local-dev"),
        max_retries=0, timeout=150,
    )
    model = model or os.getenv("OPENAI_MODEL", "claude")

    total_cap = sum(sc["capacity"].values())
    baseline_occ = {d: round(sum(sc["base_demand"][d][s][r] for s in sc["segments"]
                                 for r in sc["room_types"]) / total_cap, 3)
                    for d in sc["dates"]}
    rules = "\n".join(f"- {r}" for r in sc["business_rules_prose"])
    data = {k: sc[k] for k in ("dates", "segments", "room_types", "capacity",
                               "price", "elasticity", "budget")}
    data["baseline_occupancy_by_date"] = baseline_occ

    t0 = time.perf_counter()
    resp = client.chat.completions.create(
        model=model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content":
                f"Scenario {scenario_id} - {sc['hotel']}.\n\n"
                f"Business rules:\n{rules}\n\n"
                f"Scenario data:\n{json.dumps(data, indent=2)}"},
        ],
    )
    latency = int((time.perf_counter() - t0) * 1000)
    raw = resp.choices[0].message.content or "{}"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        parsed = {"constraints": None, "feasible": None, "notes": "unparseable"}

    return {
        "constraints": parsed.get("constraints"),
        "claimed_feasible": bool(parsed.get("feasible")),
        "notes": parsed.get("notes", ""),
        "totals": {"prompt_tokens": resp.usage.prompt_tokens,
                   "completion_tokens": resp.usage.completion_tokens,
                   "latency_ms": latency,
                   "cost_usd": pricing.cost_usd(resp.usage.prompt_tokens,
                                                resp.usage.completion_tokens,
                                                model)},
        "price_basis": pricing.basis(model),
        "steps": 1,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("scenario")
    a = ap.parse_args()
    r = run(a.scenario)
    print(json.dumps(r, indent=2)[:2000])
