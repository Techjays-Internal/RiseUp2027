#!/usr/bin/env python3
"""Write one human-readable triage report per incident from a recorded run (offline, no model).

    python3 scripts/make_triage_reports.py v0-rules
    python3 scripts/make_triage_reports.py v8-calibrated        # replays the cassette

Output: evidence/reports/triage/<variant>/<incident>.md ; the answer key is appended at the bottom for evaluation.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bosops import report  # noqa: E402
from bosops.agent import triage  # noqa: E402
from bosops.evalrun import load_json, make_llm  # noqa: E402
from bosops.gate import GateDenied, ProposalClient, utcnow  # noqa: E402
from bosops.rules_agent import triage_rules  # noqa: E402
from bosops.runbooks import SimEnv, load_specs  # noqa: E402
from bosops.store import IncidentStore  # noqa: E402
from bosops.variants import MODELS, VARIANTS  # noqa: E402


def main(variant, model="qwen2.5:1.5b"):
    model = MODELS.get(variant, model)
    tax, g, specs = load_json(ROOT / "policy/taxonomy.json"), load_json(ROOT / "policy/guardrails.json"), load_specs()
    out = ROOT / "evidence" / "reports" / "triage" / variant
    out.mkdir(parents=True, exist_ok=True)
    llm = None if variant == "v0-rules" else make_llm("cassette", model, variant, False)
    n = 0
    for d in sorted((ROOT / "incidents").iterdir()):
        store = IncidentStore(d)
        if variant == "v0-rules":
            res, _ = triage_rules(store, tax, specs, g)
            name = "rules baseline (no LLM)"
        else:
            res, _ = triage(store, llm, tax, specs, g, VARIANTS[variant])
            name = f"{variant} / {model} (replayed from cassette)"
        res["wall_s"] = 0.0  # keep reports byte-stable across replays
        proposal = None
        ans = res.get("answer")
        if ans and ans["proposed_fix"]:
            tmp = tempfile.mkdtemp()
            env = SimEnv("bos-dev", deploys=store.deploys, clock=utcnow)
            try:
                c = ProposalClient(tmp, specs, g)
                fx = ans["proposed_fix"]
                pid = c.propose(store.id, env, fx["runbook"], fx["params"], fx["rationale"])
                c.dry_run(pid, env)
                proposal = c.status(pid)
                proposal["id"] = "(gate accepted; dry run ok)"
            except GateDenied as e:
                proposal = {"id": f"REFUSED {e.code}", "status": "rejected by gate", "dry_run": None}
        (out / f"{d.name}.md").write_text(report.render(store, res, name, proposal, load_json(ROOT / "answers" / f"{d.name}.json")) + "\n")
        n += 1
    print(f"wrote {n} reports to {out}")


if __name__ == "__main__":
    main(sys.argv[1])
