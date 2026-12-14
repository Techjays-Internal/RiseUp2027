"""Run one case through: existing deterministic rules -> PydanticAI investigation -> existing verdict code.

Usage:  PYTHONPATH=src python spikes/pydanticai_investigate/run_spike.py freight/case_04
        (a bare id like case_04 is looked up under data/cases/freight). Add --test to use TestModel (offline).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from investigate_pai import build_agent, investigate  # noqa: E402

from verdictiq.agent.investigate import Investigation  # noqa: E402
from verdictiq.config import REPO_ROOT, get_settings  # noqa: E402
from verdictiq.graph import connect, load_facts, make_check_rules, verdict  # noqa: E402
from verdictiq.rules.engine import failed, load_pack_by_id  # noqa: E402


def subapi_model():
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.profiles.openai import OpenAIModelProfile
    from pydantic_ai.providers.openai import OpenAIProvider
    s = get_settings()
    # SubAPI rejects `strict` on tools and unknown fields; tell PydanticAI not to send them.
    profile = OpenAIModelProfile(openai_supports_strict_tool_definition=False,
                                 supports_forced_tool_choice=False)
    return OpenAIChatModel(s.model, provider=OpenAIProvider(base_url=s.base_url, api_key=s.api_key), profile=profile)


def run(case: str, model) -> dict:
    case_dir = REPO_ROOT / "data" / "cases" / (case if "/" in case else f"freight/{case}")
    pack = load_pack_by_id("freight_ratecard")
    tol = next((float(r.params.get("tolerance_pct", 1.0)) for r in pack.rules if r.template == "compare"), 1.0)
    state: dict = {"case_id": case_dir.name, "case_dir": str(case_dir)}
    for step in (load_facts, connect, make_check_rules(pack)):
        state.update(step(state))
    agent = build_agent(model)
    invs, spike = [], []
    if state.get("contract") is not None:
        by_line: dict = {}  # same grouping as graph.make_investigate: one investigation per line, R8 leads
        for r in (r for r in failed(state["rule_results"]) if r.investigable):
            by_line.setdefault((r.template, r.line_id), []).append(r)
        for group in by_line.values():
            lead = sorted(group, key=lambda r: r.rule_id != "R8")[0]
            si = investigate(agent, state["bundle"], state["contract"], lead, tol)
            spike.append(si)
            for r in group:
                invs.append(Investigation(rule_id=r.rule_id, line_id=si.line_id, resolution=si.resolution,
                                          remaining_overcharge=si.remaining_overcharge, steps=[],
                                          summary="; ".join(si.actions)))
    state["investigations"] = invs
    v = verdict(state)
    expected = json.loads((case_dir / "expected.json").read_text())
    return {"case": case, "verdict": v["verdict"].value, "overcharge": v["overcharge"],
            "expected": expected["verdict"], "expected_overcharge": expected.get("expected_overcharge", 0.0),
            "correct": v["verdict"].value == expected["verdict"]
            and abs(v["overcharge"] - expected.get("expected_overcharge", 0.0)) < 0.01,
            "llm_calls": sum(s.llm_calls for s in spike), "tokens": sum(s.tokens for s in spike),
            "latency_ms": round(sum(s.latency_ms for s in spike), 1),
            "investigations": [s.model_dump(exclude={"llm_calls", "tokens", "latency_ms"}) for s in spike]}


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--test" in sys.argv:
        from pydantic_ai.models.test import TestModel
        mdl = TestModel()
    else:
        mdl = subapi_model()
    print(json.dumps(run(args[0] if args else "case_04", mdl), indent=1, default=str))
