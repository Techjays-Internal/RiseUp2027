"""Run the same scenarios against one framework spike.

    .venv/bin/python experiments/run_comparison.py --framework langgraph
    .venv/bin/python experiments/run_comparison.py --framework crewai-multi --scenarios S1

Scenarios
  S1  live question (evals T3_multi_tool), limit 5 model calls
  S2  invalid tool arguments sent through the framework's tool layer
  S3  MFapi.in unreachable (MFAPI_BASE_URL overridden to a closed port)
  S4  live question with the limit lowered to 2 model calls
"""

import argparse
import importlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import QUESTION, ROOT, SpikeTrace, load_settings  # noqa: E402

FRAMEWORKS = {
    "langchain": ("langchain_spike.agent", {}),
    "langgraph": ("langgraph_spike.agent", {}),
    "crewai": ("crewai_spike.agent", {"variant": "single"}),
    "crewai-multi": ("crewai_spike.agent", {"variant": "multi"}),
}

INVALID_CALLS = [
    ("get_mutual_fund_nav", {"scheme_code": "abc"}),
    ("get_mutual_fund_nav", {"scheme_code": "102000"}),
    ("search_mutual_funds", {}),
    ("search_mutual_funds", {"query": ""}),
    ("search_mutual_funds", {"query": "HDFC", "limit": 5}),
]


def grounding(trace: SpikeTrace) -> dict:
    """Check the answer against what the tools actually returned."""
    answer = (trace.final_answer or "").replace(",", "")
    found_codes, navs = set(), []
    for t in trace.tool_calls:
        r = t["result"] if isinstance(t["result"], dict) else {}
        if t["name"] == "search_mutual_funds" and r.get("ok"):
            found_codes |= {x["scheme_code"] for x in r["data"]["results"]}
        if t["name"] == "get_mutual_fund_nav" and r.get("ok"):
            navs.append(r["data"])
    nav_codes = []
    for t in trace.tool_calls:
        if t["name"] == "get_mutual_fund_nav" and isinstance(t["arguments"], dict):
            try:
                nav_codes.append(int(t["arguments"].get("scheme_code")))
            except (TypeError, ValueError):
                nav_codes.append(t["arguments"].get("scheme_code"))
    return {
        "nav_codes_from_search": all(c in found_codes for c in nav_codes) if nav_codes else None,
        "navs_retrieved": [f"{n['scheme_code']}={n['nav']}@{n['nav_date']}" for n in navs],
        "answer_has_tool_nav": any(n["nav"].rstrip("0").rstrip(".") in answer for n in navs) if navs else None,
        "answer_has_tool_date": any(n["nav_date"] in answer for n in navs) if navs else None,
    }


def report(scenario: str, trace: SpikeTrace) -> dict:
    path = trace.save(scenario)
    print(trace.render())
    print(f"\nANSWER ({trace.status}):\n{trace.final_answer}\n")
    summary = {"scenario": scenario, "status": trace.status, **trace.to_dict()["summary"],
               "errors": trace.errors, "grounding": grounding(trace), "trace_file": str(path.relative_to(ROOT))}
    print("SUMMARY:", json.dumps(summary, ensure_ascii=False))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--framework", required=True, choices=FRAMEWORKS)
    parser.add_argument("--scenarios", default="S1,S2,S3,S4")
    args = parser.parse_args()

    module_name, extra = FRAMEWORKS[args.framework]
    spike = importlib.import_module(module_name)
    scenarios = args.scenarios.split(",")
    results = []

    if "S1" in scenarios:
        print(f"\n===== {args.framework} S1: live question =====")
        results.append(report("S1", spike.run(QUESTION, 5, load_settings(), **extra)))

    if "S2" in scenarios:
        print(f"\n===== {args.framework} S2: invalid tool arguments =====")
        s2 = []
        for name, call_args in INVALID_CALLS:
            outcome = spike.invoke_tool_layer(name, call_args, load_settings())
            print(f"  {name}({json.dumps(call_args)}) -> {outcome[:260]}")
            s2.append({"call": f"{name}({json.dumps(call_args)})", "outcome": outcome[:400]})
        results.append({"scenario": "S2", "calls": s2})

    if "S3" in scenarios:
        print(f"\n===== {args.framework} S3: MFapi.in unreachable =====")
        previous = os.environ.get("MFAPI_BASE_URL")
        os.environ["MFAPI_BASE_URL"] = "http://127.0.0.1:9"
        try:
            results.append(report("S3", spike.run(QUESTION, 5, load_settings(), **extra)))
        finally:
            if previous is None:
                os.environ.pop("MFAPI_BASE_URL", None)
            else:
                os.environ["MFAPI_BASE_URL"] = previous

    if "S4" in scenarios:
        print(f"\n===== {args.framework} S4: limit = 2 model calls =====")
        results.append(report("S4", spike.run(QUESTION, 2, load_settings(), **extra)))

    out = ROOT / "traces" / "experiments" / f"summary_{args.framework}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False, default=str))
    print(f"\nSummary written to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
