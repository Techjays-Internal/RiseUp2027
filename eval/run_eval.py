"""Run the agent over the incident library and score it.

    python eval/run_eval.py --prompt v1 --mode replay      # fresh clone: no key, no network
    python eval/run_eval.py --prompt v2 --mode record      # live: needs GEMINI_API_KEY

Per incident it writes the trace (results/traces/), a readable triage report (results/reports/), and
turns the agent's suggested runbook into a gated proposal plus dry run (results/actions/audit-*.jsonl).
Nothing is executed: execution needs a human approval (runbooks/cli.py).

Scores, against incidents/*/truth.json (which the agent cannot read):
  top1      first hypothesis has the true root cause
  top1_lenient  first hypothesis is the true cause or one of truth.also_acceptable (D73)
  top3      any hypothesis has the true cause
  runbook   suggested runbook equals the expected one ('escalate' included)
  grounded  every evidence id the agent cited exists and was returned to it by a tool in that run
"""
import argparse, csv, json, pathlib, statistics, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from triage.agent import triage, MODEL
from triage.tools import EvidenceStore
from runbooks.gate import Gate, GateError
from runbooks.sim import SimBackend


def score(inc_dir, out):
    truth = json.loads((inc_dir / "truth.json").read_text(encoding="utf-8"))
    r = out["report"] or {}
    hyps = r.get("hypotheses") or []
    causes = [h.get("root_cause") for h in hyps]
    store = EvidenceStore(inc_dir)
    cited = [e for h in hyps for e in h.get("evidence", [])]
    bad = [e for e in cited if not store.exists(e) or e not in out["seen"]]
    return {"incident": inc_dir.name, "difficulty": truth["difficulty"], "truth": truth["root_cause"],
            "predicted": causes[0] if causes else None, "confidence": hyps[0].get("confidence") if hyps else None,
            "top1": int(bool(causes) and causes[0] == truth["root_cause"]),
            "top1_lenient": int(bool(causes) and causes[0] in [truth["root_cause"], *truth.get("also_acceptable", [])]), "top3": int(truth["root_cause"] in causes),
            "expected_runbook": truth["runbook"], "runbook": r.get("runbook"), "runbook_ok": int(r.get("runbook") == truth["runbook"]),
            "cited": len(cited), "ungrounded": len(bad), "grounded": int(bool(cited) and not bad), "bad_ids": " ".join(bad),
            "tool_calls": out["tool_calls"], "tokens_in": out["usage"]["prompt"], "tokens_out": out["usage"]["output"] + out["usage"]["thinking"]}


def report_md(inc_dir, out, s, gate_result):
    alert = json.loads((inc_dir / "alert.json").read_text(encoding="utf-8"))
    r = out["report"] or {}
    L = [f"# {inc_dir.name}: {alert['name']} on {alert['service']} ({alert['env']})", "", f"> {alert['summary']}", "",
         f"**Agent summary:** {r.get('summary', '(no report)')}", "", "| # | Root cause | Confidence | Evidence | Confirm if | Rule out if |", "|---|---|---|---|---|---|"]
    for i, h in enumerate(r.get("hypotheses") or [], 1):
        L.append(f"| {i} | `{h.get('root_cause')}`: {h.get('statement', '')} | {h.get('confidence')} | {', '.join(f'`{e}`' for e in h.get('evidence', []))} | {h.get('confirm_if', '')} | {h.get('rule_out_if', '')} |")
    L += ["", f"**Suggested runbook:** `{r.get('runbook')}` {r.get('runbook_params_json') or ''} — {r.get('runbook_rationale', '')}",
          "", f"**Gate:** {gate_result}", "",
          f"**Scored against truth:** true cause `{s['truth']}`, top-1 {'✅' if s['top1'] else '❌'}, top-3 {'✅' if s['top3'] else '❌'}, "
          f"runbook {'✅' if s['runbook_ok'] else '❌'} (expected `{s['expected_runbook']}`), evidence grounded {'✅' if s['grounded'] else '❌ ' + s['bad_ids']}",
          "", f"Trace: `results/traces/{{prompt}}/{inc_dir.name}.jsonl` · {out['tool_calls']} tool calls"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", default="v2")
    ap.add_argument("--mode", choices=["record", "replay"], default="replay")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    res = ROOT / "results"
    audit = res / "actions" / f"audit-eval-{a.prompt}.jsonl"
    audit.parent.mkdir(parents=True, exist_ok=True)
    audit.write_text("", encoding="utf-8")
    rows = []
    for inc in sorted((ROOT / "incidents").glob("INC-*")):
        if a.only and inc.name not in a.only:
            continue
        out = triage(inc, a.prompt, res / "cassettes" / a.prompt / f"{inc.name}.jsonl", a.mode, res / "traces" / a.prompt / f"{inc.name}.jsonl")
        s = score(inc, out)
        env = json.loads((inc / "alert.json").read_text(encoding="utf-8"))["env"]
        r = out["report"] or {}
        gate = Gate(SimBackend(inc), audit)
        try:
            p = gate.propose(inc.name, r.get("runbook") or "escalate", json.loads(r.get("runbook_params_json") or "{}"), env,
                             rationale=r.get("runbook_rationale", ""))
            if p["status"] == "escalated":
                g = "escalated to a human; no action proposed"
            else:
                plan = gate.dry_run(p["id"])
                g = (f"proposal `{p['id']}` accepted; dry run {'**failed**: ' + json.dumps(plan['preconditions_failed']) if plan['preconditions_failed'] else 'passed'}"
                     f"; would run `{plan['steps'][0].get('command', plan['steps'][0]['action'])}`; waiting for human approval (not executed)")
        except GateError as e:
            g = f"**refused by the gate**: {e}"
        s["gate"] = g.split(";")[0].replace("*", "")
        rows.append(s)
        d = res / "reports" / a.prompt; d.mkdir(parents=True, exist_ok=True)
        (d / f"{inc.name}.md").write_text(report_md(inc, out, s, g).replace("{prompt}", a.prompt), encoding="utf-8", newline="\n")
        print(f"{inc.name} {s['difficulty']:6} truth={s['truth']:28} pred={str(s['predicted']):28} top1={s['top1']} top3={s['top3']} rb={s['runbook_ok']} grounded={s['grounded']}")
    d = res / "eval"; d.mkdir(parents=True, exist_ok=True)
    with (d / f"scores-{a.prompt}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    n = len(rows)
    m = lambda k: sum(r[k] for r in rows)
    conf_ok = [r["confidence"] for r in rows if r["top1"] and r["confidence"] is not None]
    conf_bad = [r["confidence"] for r in rows if not r["top1"] and r["confidence"] is not None]
    summary = {"prompt": a.prompt, "model": MODEL, "incidents": n, "top1": m("top1"), "top1_lenient": m("top1_lenient"), "top3": m("top3"), "runbook_ok": m("runbook_ok"),
               "grounded": m("grounded"), "mean_conf_when_right": round(statistics.mean(conf_ok), 2) if conf_ok else None,
               "mean_conf_when_wrong": round(statistics.mean(conf_bad), 2) if conf_bad else None,
               "tool_calls_mean": round(statistics.mean(r["tool_calls"] for r in rows), 1),
               "tokens_in": m("tokens_in"), "tokens_out": m("tokens_out"),
               "by_difficulty": {d: f"{sum(r['top1'] for r in rows if r['difficulty'] == d)}/{sum(1 for r in rows if r['difficulty'] == d)}" for d in ("easy", "medium", "hard")}}
    (d / f"summary-{a.prompt}.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
