"""Run WarrantyLens on one or more claims and print a readable report for a finance manager.

Each stage is one step the agent chose: the model picked a tool, and the tool returned the facts.
The full machine-readable trace (every model call, tool call, guard, tokens, latency and cost) is
saved to traces/, and the run and any draft are stored in state/warrantylens.db.

Usage: python run_agent.py W-1002 [W-1003 ...]
       python run_agent.py W-1001 --fault check_supplier_contract:fail     # break a tool on purpose
Fault modes: flaky (fails once), fail, slow (times out), malformed, empty
"""
import os
import sys

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from warrantylens.agent import run_claim
from warrantylens.harness import parse_faults
from warrantylens.report import NEXT_STEP, REASONS, STAGES, facts, rs

LINE = "-" * 76


def show(trace: dict) -> None:
    d = trace["decision"]
    if d and d["decision"] == "RECOVER":
        headline = f"RECOVER {rs(d['amount'])} from {d['supplier']}"
    elif d:
        headline = d["decision"].replace("_", " ")
    else:
        headline = f"NO DECISION ({trace['status'].lower()})"
    print(f"\n{LINE}\nClaim {trace['claim_id']}  ->  {headline}\n{LINE}")

    n = 0
    steps = trace["steps"]
    for i, s in enumerate(steps):
        if s["type"] != "model_call":
            continue
        n += 1
        tool = s["requested"][0]["tool"] if s["requested"] else None
        nxt = steps[i + 1] if i + 1 < len(steps) and steps[i + 1]["type"] == "tool_call" else None
        ms = s["latency_ms"] + (nxt["latency_ms"] if nxt else 0)
        print(f"Stage {n}  {STAGES.get(tool, 'Agent review'):<29} {ms / 1000:5.1f} s  "
              f"{s['input_tokens'] + s['output_tokens']:>7,} tokens  ${s['cost_usd']:.4f}")
        if nxt:
            extra = f" (attempts: {nxt['attempts']})" if nxt["attempts"] > 1 else ""
            for line in facts(nxt["tool"], nxt["result"]):
                print(f"         {line}{extra}")
                extra = ""

    print(LINE)
    for g in trace["guards"]:
        print(f"Guard      [{g['kind']}] {g['message']}")
    if trace["error"]:
        print(f"Error      {trace['error']}")
    if trace["stopped"]:
        print(f"Stopped    {trace['stopped']['kind']}: {trace['stopped']['message']}")
    if d:
        print(f"Decision   {d['decision']} ({d['reason_code']})")
        print(f"Reason     {REASONS.get(d['reason_code'], d['reason_code'])}")
        if d["part_number"] or d["supplier"]:
            print(f"Part       {d['part_number'] or '-'}    Supplier: {d['supplier'] or '-'}")
        if d["amount"] is not None:
            print(f"Amount     {rs(d['amount'])}")
        print(f"Why        {d['explanation']}")
    if trace["grounding_errors"]:
        print(f"Blocked    Grounding check failed, no draft created: {'; '.join(trace['grounding_errors'])}")
    elif trace["draft"]:
        dr = trace["draft"]
        note = " (a draft for this claim already exists)" if dr.get("already_exists") else ""
        print(f"Draft      {dr.get('draft_id', '')} recovery claim to {dr['to_supplier']} for {rs(dr['amount'])}, "
              f"status {dr['status']}{note}")
    if d and not trace["grounding_errors"]:
        print(f"Next step  {NEXT_STEP[d['decision']]}")
    t = trace["totals"]
    plural = lambda k, word: f"{k} {word}" + ("" if k == 1 else "s")
    print(f"Run        {plural(t['model_calls'], 'model call')} | {plural(t['tool_calls'], 'tool call')} | "
          f"{t['input_tokens'] + t['output_tokens']:,} tokens | ${t['cost_usd']:.4f} | {t['latency_ms'] / 1000:.1f} s")
    print(f"Trace      {trace.get('trace_file')}")


if __name__ == "__main__":
    args = sys.argv[1:]
    faults = {}
    if "--fault" in args:
        i = args.index("--fault")
        faults = parse_faults(args[i + 1] if i + 1 < len(args) else "")
        del args[i:i + 2]
    if not args:
        sys.exit(__doc__)
    for claim_id in args:
        show(run_claim(claim_id, faults=faults))
