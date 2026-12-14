"""Human side of the gate: take the agent's suggestion for one incident, dry-run it, ask a person to
approve it, then execute it against the simulated BOS.

    python runbooks/cli.py INC-05                  # uses the agent's suggestion from results/eval (prompt v2)
    python runbooks/cli.py INC-05 --runbook rollback_deploy --params '{"deploy_id": "d-420"}'

Approval is typed at the terminal: approver name (must be in guardrails/policy.json) and the proposal id.
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runbooks.gate import Gate, GateError
from runbooks.sim import SimBackend


def agent_suggestion(incident, prompt):
    trace = ROOT / "results" / "traces" / prompt / f"{incident}.jsonl"
    for line in reversed(trace.read_text(encoding="utf-8").splitlines()):
        e = json.loads(line)
        if e["kind"] == "report":
            r = e["report"]
            return r["runbook"], json.loads(r.get("runbook_params_json") or "{}"), r.get("runbook_rationale", "")
    raise SystemExit(f"no report in {trace}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("incident")
    ap.add_argument("--prompt", default="v2")
    ap.add_argument("--runbook")
    ap.add_argument("--params", default="{}")
    ap.add_argument("--env")
    a = ap.parse_args()
    inc = ROOT / "incidents" / a.incident
    env = a.env or json.loads((inc / "alert.json").read_text(encoding="utf-8"))["env"]
    if a.runbook:
        rb, params, why = a.runbook, json.loads(a.params), "given on the command line"
    else:
        rb, params, why = agent_suggestion(a.incident, a.prompt)
    audit = ROOT / "results" / "actions" / f"audit-cli-{a.incident}.jsonl"
    gate = Gate(SimBackend(inc), audit)
    print(f"Incident {a.incident} ({env}). Suggested runbook: {rb} {json.dumps(params)}\n  why: {why}")
    try:
        p = gate.propose(a.incident, rb, params, env, by="triage-agent", rationale=why)
        if p["status"] == "escalated":
            print("Escalated: no runbook applies; a human takes it from here."); return
        plan = gate.dry_run(p["id"])
        print(f"\nProposal {p['id']} (hash {p['hash']}). Dry run, nothing changed:")
        for s in plan["steps"]:
            print(f"  would run: {s.get('command', s['action'])}")
        for s in plan["rollback"]:
            print(f"  rollback:  {s.get('command', s['action'])}")
        if plan["preconditions_failed"]:
            print(f"  PRECONDITIONS FAILED: {plan['preconditions_failed']}")
        approver = input("\nApprover name (blank to reject): ").strip()
        if not approver:
            gate._log("approval", outcome="rejected", proposal=p["id"]); print("Rejected. Nothing ran."); return
        confirm = input(f"Type the proposal id ({p['id']}) to approve: ").strip()
        aid = gate.approve(p["id"], approver, confirm)
        print(f"Approved as {aid}. Executing...")
        print("Result:", gate.execute(p["id"], aid, by=approver))
    except GateError as e:
        print(f"\nREFUSED BY THE GATE: {e}")
    print(f"\nAudit log: {audit.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
