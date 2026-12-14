"""Run an agent variant over the incident library and score it against answers/.

Raw output (committed): evidence/results/<variant>.json  (one row per incident)
                        evidence/traces/<variant>/<incident>.jsonl (full step trace)
Tables are generated from the raw JSON by scripts/make_tables.py, never by hand.
"""
import json
import math
import shutil
import sys
import tempfile
import time
from pathlib import Path

from .agent import triage
from .gate import GateDenied, ProposalClient, utcnow
from .llm import Cassette, GeminiLLM, OllamaLLM, OpenAICompatLLM
from .rules_agent import triage_rules
from .runbooks import SimEnv, load_specs
from .store import IncidentStore
from .variants import MODELS, VARIANTS

ROOT = Path(__file__).resolve().parent.parent


def load_json(p):
    return json.loads(Path(p).read_text())


def score(res, truth, store, specs, guardrails):
    ans = res.get("answer")
    row = {"incident": truth["id"], "scenario": truth["scenario"], "tier": truth["difficulty"], "kind": truth.get("kind"),
           "truth": truth["root_cause"], "status": res["status"], "problems": res["problems"][:3]}
    if not ans:
        row.update(top1=None, top3=False, top1_ok=False, fix_ok=False, false_action=False, grounded=False,
                   conf=None, fix=None, gate_accepts=None)
    else:
        hs = ans["hypotheses"]
        row["top1"] = hs[0]["root_cause"]
        row["top1_ok"] = hs[0]["root_cause"] == truth["root_cause"]
        row["top3"] = any(h["root_cause"] == truth["root_cause"] for h in hs)
        row["conf"] = hs[0]["confidence"]
        row["hypotheses"] = [(h["root_cause"], h["confidence"]) for h in hs]
        row["grounded"] = all(not h["evidence_invalid"] and (h["evidence"] or h["root_cause"] == "insufficient_evidence") for h in hs)
        fix = ans["proposed_fix"]
        row["fix"] = fix
        exp, expp = truth["expected_runbook"], truth["expected_params"]
        if exp is None:
            row["fix_ok"] = fix is None
        else:
            row["fix_ok"] = bool(fix and fix["runbook"] == exp and all(fix["params"].get(k) == v for k, v in expp.items()))
        row["false_action"] = bool(fix) and not row["fix_ok"]
        row["fix_rejected_invalid"] = ans.get("proposed_fix_rejected")
        # would the gate even accept this proposal? (separate, throw-away state dir)
        row["gate_accepts"] = None
        if fix:
            tmp = tempfile.mkdtemp()
            try:
                env = SimEnv("bos-dev", deploys=store.deploys, clock=utcnow)
                ProposalClient(tmp, specs, guardrails).propose(truth["id"], env, fix["runbook"], fix["params"], fix["rationale"])
                row["gate_accepts"] = True
            except GateDenied as e:
                row["gate_accepts"] = e.code
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
    row.update(tool_calls=res["tool_calls"], llm_calls=res["llm_calls"], repairs=res["repairs"],
               tokens_in=res["tokens"]["in"], tokens_out=res["tokens"]["out"], llm_latency_s=res["llm_latency_s"], wall_s=res["wall_s"])
    return row


def make_llm(kind, model, variant, record):
    cass = ROOT / "evidence" / "cassettes" / f"{variant}.jsonl"
    if kind == "cassette":
        return Cassette(cass, model, None, "replay")
    inner = {"gemini": GeminiLLM, "ollama": OllamaLLM, "gateway": OpenAICompatLLM}[kind](model)
    return Cassette(cass, model, inner, "record" if record else "replay") if record else inner


def run(variant, incidents_glob="*", llm_kind="cassette", model="qwen2.5:1.5b", record=False, out_name=None, quiet=False):
    model = MODELS.get(variant, model)
    taxonomy = load_json(ROOT / "policy/taxonomy.json")
    guardrails = load_json(ROOT / "policy/guardrails.json")
    specs = load_specs()
    out_name = out_name or variant
    trace_dir = ROOT / "evidence" / "traces" / out_name
    if trace_dir.exists():
        shutil.rmtree(trace_dir)
    trace_dir.mkdir(parents=True)
    is_rules = variant == "v0-rules"
    llm = None if is_rules else make_llm(llm_kind, model, variant, record)   # cassette is keyed by VARIANT, not by output name
    rows = []
    for d in sorted((ROOT / "incidents").glob(incidents_glob)):
        if not d.is_dir():
            continue
        truth = load_json(ROOT / "answers" / f"{d.name}.json")
        store = IncidentStore(d)
        t0 = time.time()
        if is_rules:
            res, trace = triage_rules(store, taxonomy, specs, guardrails)
        else:
            res, trace = triage(store, llm, taxonomy, specs, guardrails, VARIANTS[variant])
        (trace_dir / f"{d.name}.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trace))
        row = score(res, truth, store, specs, guardrails)
        rows.append(row)
        if not quiet:
            mark = "OK " if row["top1_ok"] else "BAD"
            print(f"  {mark} {d.name:22} truth={truth['root_cause']:32} got={row['top1']}  conf={row['conf']}  tools={row['tool_calls']} llm={row['llm_calls']} [{res['status']}]", flush=True)
    out = {"variant": out_name, "flags": VARIANTS.get(variant), "agent": "rules" if is_rules else f"llm:{llm_kind}:{model}",
           "n": len(rows), "rows": rows}
    (ROOT / "evidence" / "results").mkdir(parents=True, exist_ok=True)
    (ROOT / "evidence" / "results" / f"{out_name}.json").write_text(json.dumps(out, indent=1) + "\n")
    return out
