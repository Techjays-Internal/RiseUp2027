"""bosops command line.  python3 -m bosops <command> ...

  eval    run a variant over the incident library and write raw results
  triage  triage ONE incident and print the report (optionally propose the fix to the gate)
  approve / execute / rollback / status   the HUMAN side of the approval gate
"""
import argparse
import json
import sys
from pathlib import Path

from . import report
from .agent import triage
from .evalrun import ROOT, load_json, make_llm, run
from .gate import GateDenied, OperatorConsole, ProposalClient, utcnow
from .rules_agent import triage_rules
from .runbooks import SimEnv, load_specs
from .store import IncidentStore
from .variants import VARIANTS


def _env(name, live, incident):
    deploys = IncidentStore(ROOT / "incidents" / incident).deploys if incident else []
    if live:
        from .live import LiveEnv
        return LiveEnv(name, deploys=deploys, clock=utcnow)
    return SimEnv(name, deploys=deploys, clock=utcnow)


def _gate_parts(state):
    specs, g = load_specs(), load_json(ROOT / "policy/guardrails.json")
    return specs, g, Path(state)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="bosops")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("eval")
    e.add_argument("--variant", default="v0-rules")
    e.add_argument("--incidents", default="*")
    e.add_argument("--llm", default="cassette", choices=["cassette", "ollama", "gemini", "gateway"])
    e.add_argument("--model", default="qwen2.5:1.5b")
    e.add_argument("--record", action="store_true", help="call the real LLM and append to the cassette")
    e.add_argument("--out-name")
    t = sub.add_parser("triage", help="triage one incident; optionally propose the fix to the gate")
    t.add_argument("incident")
    t.add_argument("--variant", default="v0-rules")
    t.add_argument("--llm", default="cassette", choices=["cassette", "ollama", "gemini", "gateway"])
    t.add_argument("--model", default="qwen2.5:1.5b")
    t.add_argument("--env", default="bos-dev")
    t.add_argument("--live", action="store_true", help="use the real Week 2 Docker stack for restart_service/warm_model")
    t.add_argument("--propose", action="store_true", help="send the proposed fix to the approval gate (dry-runs it)")
    t.add_argument("--state", default=str(ROOT / "state"))
    t.add_argument("--show-truth", action="store_true")
    t.add_argument("--out")
    pr = sub.add_parser("propose", help="a HUMAN proposes a runbook by hand (same validation and dry run as an agent proposal)")
    pr.add_argument("incident"); pr.add_argument("runbook"); pr.add_argument("params", help='JSON, e.g. \'{"service":"model-gateway"}\'')
    pr.add_argument("--env", default="bos-dev"); pr.add_argument("--live", action="store_true"); pr.add_argument("--state", default=str(ROOT / "state"))
    for name in ("approve", "reject"):
        c = sub.add_parser(name)
        c.add_argument("proposal"); c.add_argument("--as", dest="who", required=True); c.add_argument("--state", default=str(ROOT / "state"))
    x = sub.add_parser("execute")
    x.add_argument("proposal"); x.add_argument("--env", default="bos-dev"); x.add_argument("--live", action="store_true"); x.add_argument("--state", default=str(ROOT / "state"))
    r = sub.add_parser("rollback")
    r.add_argument("proposal"); r.add_argument("--as", dest="who", required=True); r.add_argument("--env", default="bos-dev"); r.add_argument("--live", action="store_true"); r.add_argument("--state", default=str(ROOT / "state"))
    st = sub.add_parser("status")
    st.add_argument("proposal"); st.add_argument("--state", default=str(ROOT / "state"))
    au = sub.add_parser("audit")
    au.add_argument("--state", default=str(ROOT / "state"))
    a = ap.parse_args(argv)
    if a.cmd == "eval":
        if a.variant not in VARIANTS and a.variant != "v0-rules":
            print(f"unknown variant {a.variant}; known: v0-rules, {', '.join(VARIANTS)}")
            return 2
        out = run(a.variant, a.incidents, a.llm, a.model, a.record, a.out_name)
        ok = sum(r["top1_ok"] for r in out["rows"])
        print(f"{out['variant']}: top-1 {ok}/{out['n']}")
        return 0
    if a.cmd == "triage":
        return _triage(a)
    specs, g, state = _gate_parts(a.state)
    try:
        if a.cmd == "audit":
            op = OperatorConsole(state, specs, g)
            ok, msg = op.audit.verify()
            for e in op.audit.entries():
                print(f"{e['seq']:>3} {e['ts']} {e['actor']:<9} {e['event']:<18} {e['incident']} {e['proposal'] or ''} {json.dumps(e['data'])[:110]}")
            print("audit chain:", "VALID" if ok else "BROKEN", msg)
            return 0 if ok else 1
        if a.cmd == "propose":
            env = _env(a.env, a.live, a.incident)
            client = ProposalClient(state, specs, g)
            pid = client.propose(a.incident, env, a.runbook, json.loads(a.params), "manual proposal by operator", proposer="operator")
            print(f"proposal {pid}; dry run: {client.dry_run(pid, env, actor='operator')['plan']}")
            return 0
        op = OperatorConsole(state, specs, g)
        if a.cmd == "status":
            print(json.dumps(op.status(a.proposal), indent=1))
        elif a.cmd == "approve":
            op.approve(a.proposal, a.who)
            print(f"approved by {a.who}; valid {g['approval_ttl_seconds']}s; now: python3 -m bosops execute {a.proposal}")
        elif a.cmd == "reject":
            op.reject(a.proposal, a.who)
            print("rejected")
        elif a.cmd in ("execute", "rollback"):
            rec = json.loads((state / "proposals" / f"{a.proposal}.json").read_text()) if (state / "proposals" / f"{a.proposal}.json").exists() else {}
            env = _env(a.env, a.live, rec.get("incident"))
            if a.cmd == "execute":
                res = op.execute(a.proposal, env)
                print(f"executed ({res['mode']}), verified={res['verified']}")
            else:
                op.rollback(a.proposal, env, a.who)
                print("rolled back")
    except GateDenied as e:
        print(f"DENIED  {e.code}: {e.detail}")
        return 3
    return 0


def _triage(a):
    taxonomy = load_json(ROOT / "policy/taxonomy.json")
    specs, g, state = _gate_parts(a.state)
    d = ROOT / "incidents" / a.incident
    if not d.is_dir():
        print(f"no such incident {a.incident}; ls incidents/")
        return 2
    store = IncidentStore(d)
    if a.variant == "v0-rules":
        res, trace = triage_rules(store, taxonomy, specs, g)
        name = "rules baseline (no LLM)"
    else:
        llm = make_llm(a.llm, a.model, a.variant, False)
        res, trace = triage(store, llm, taxonomy, specs, g, VARIANTS[a.variant])
        name = f"{a.variant} / {a.llm}:{a.model}"
    proposal = None
    if a.propose and res.get("answer") and res["answer"]["proposed_fix"]:
        env = _env(a.env, a.live, a.incident)
        client = ProposalClient(state, specs, g)
        fx = res["answer"]["proposed_fix"]
        try:
            pid = client.propose(a.incident, env, fx["runbook"], fx["params"], fx["rationale"])
            client.dry_run(pid, env)
            proposal = client.status(pid)
        except GateDenied as e:
            print(f"GATE REFUSED the agent's proposal: {e.code}: {e.detail}")
    truth = load_json(ROOT / "answers" / f"{a.incident}.json") if a.show_truth else None
    md = report.render(store, res, name, proposal, truth)
    print(md)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(md + "\n")
        tp = Path(a.out).with_suffix(".trace.jsonl")
        tp.write_text("".join(json.dumps(t) + "\n" for t in trace))
    return 0


if __name__ == "__main__":
    sys.exit(main())
