"""Run WarrantyLens on one or more claims and print a readable report for a finance manager.

Each stage is one step the agent chose: the model picked a tool, and the tool returned the facts.
The full machine-readable trace (every model call, tool call, result, tokens and latency) is saved
to traces/.

Usage: python run_agent.py W-1002 [W-1003 ...]
"""
import os
import sys

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from warrantylens.agent import run_claim

STAGES = {
    "get_claim": "Claim intake",
    "get_vehicle_build": "Part identification",
    "check_recovery_history": "Duplicate check",
    "check_supplier_contract": "Contract and warranty check",
    "final_result": "Recovery decision",
}

REASONS = {
    "COVERED_IN_WINDOW": "Supplier part failed inside the contract warranty window",
    "OUTSIDE_WARRANTY_WINDOW": "Part failed after the contract warranty window ended",
    "NOT_SUPPLIER_FAULT": "Not a part defect (accident, misuse or neglect)",
    "DUPLICATE_CLAIM": "This repair was already recovered from the supplier",
    "IN_HOUSE_PART": "Part is made in-house, so there is no supplier to recover from",
    "PART_NOT_IDENTIFIED": "The failed part could not be identified with confidence",
    "NO_CONTRACT": "No supplier warranty contract is on file for this part",
    "CLAIM_NOT_FOUND": "Claim ID is not in the warranty records",
}

NEXT_STEP = {
    "RECOVER": "Review the drafted recovery claim and approve it. Nothing has been sent.",
    "NO_RECOVERY": "No recovery to raise for this claim.",
    "NEEDS_INFO": "A person needs to review this claim and add the missing information.",
}

LINE = "-" * 76


def rs(n) -> str:
    return f"Rs {n:,}"


def facts(tool: str, r: dict) -> list[str]:
    """Plain-language summary of what a tool returned."""
    if tool == "get_claim":
        if not r.get("found"):
            return ["Claim ID not found in warranty records"]
        return [f"Vehicle {r['vehicle_id']} | part {r['part_number'] or 'missing on the claim'} | "
                f"failed {r['failure_date']}",
                f"Mechanic note: \"{r['mechanic_note']}\"",
                f"Repair cost: parts {rs(r['parts_cost'])} + labour {rs(r['labour_cost'])}"]
    if tool == "get_vehicle_build":
        if not r.get("found"):
            return ["Vehicle not found"]
        return [f"Vehicle {r['vehicle_id']} ({r['model']}), sold {r['sale_date']}",
                "Build record: " + ", ".join(f"{p['part_number']} {p['component']}" for p in r["parts"])]
    if tool == "check_recovery_history":
        if not r.get("found"):
            return ["Claim not found"]
        if not r["already_recovered"]:
            return ["No earlier recovery for this repair"]
        return [f"Already recovered: {m['recovery_id']} on claim {m['claim_id']}, {rs(m['amount'])} ({m['status']})"
                for m in r["matches"]]
    if tool == "check_supplier_contract":
        s = r["status"]
        if s == "CLAIM_NOT_FOUND":
            return ["Claim not found"]
        if s == "UNKNOWN_PART":
            return [f"Part {r['part_number']} is not in the parts catalogue"]
        if s == "IN_HOUSE_PART":
            return [f"{r['part_number']} {r['component']} is made in-house (no supplier)"]
        if s == "NO_CONTRACT":
            return [f"{r['part_number']} {r['component']} | supplier {r['supplier']} | no contract on file"]
        lines = [f"{r['part_number']} {r['component']} | supplier {r['supplier']} | "
                 f"{r['coverage_months']}-month contract",
                 f"Sold {r['sale_date']}, failed {r['failure_date']} ({r['months_in_service']} months in service), "
                 f"window ends {r['window_end']}"]
        if s == "OUTSIDE_WINDOW":
            return lines + ["Outside the warranty window"]
        labour = min(r["labour_cost"], r["labour_cap"])
        capped = f" (capped from {rs(r['labour_cost'])})" if labour < r["labour_cost"] else ""
        return lines + [f"Inside the window. Owed: parts {rs(r['parts_cost'])} + labour {rs(labour)}{capped} "
                        f"= {rs(r['amount_owed'])}"]
    return []


def stages(steps: list) -> list[tuple]:
    """Pair each model call with the tool it chose: one stage = the agent's choice + the facts it got back."""
    out, i = [], 0
    while i < len(steps):
        s = steps[i]
        i += 1
        if s["type"] != "model_call":
            continue
        tool = s["requested"][0]["tool"] if s["requested"] else None
        ms = s["latency_ms"] or 0
        result = None
        if i < len(steps) and steps[i]["type"] == "tool_call":
            result = steps[i]
            ms += result["latency_ms"]
            i += 1
        tokens = (s["input_tokens"] or 0) + (s["output_tokens"] or 0)
        out.append((STAGES.get(tool, "Agent review"), ms, tokens,
                    facts(result["tool"], result["result"]) if result else []))
    return out


def show(trace: dict) -> None:
    d = trace["decision"]
    if d and d["decision"] == "RECOVER":
        headline = f"RECOVER {rs(d['amount'])} from {d['supplier']}"
    elif d:
        headline = d["decision"].replace("_", " ")
    else:
        headline = "NO DECISION (run failed)"
    print(f"\n{LINE}\nClaim {trace['claim_id']}  ->  {headline}\n{LINE}")

    for n, (name, ms, tokens, lines) in enumerate(stages(trace["steps"]), 1):
        print(f"Stage {n}  {name:<29} {ms / 1000:5.1f} s  {tokens:>7,} tokens")
        for line in lines:
            print(f"         {line}")

    print(LINE)
    if trace["error"]:
        print(f"Error      {trace['error']}")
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
        print(f"Draft      Recovery claim to {trace['draft']['to_supplier']} for {rs(trace['draft']['amount'])}, "
              f"status {trace['draft']['status']}")
    if d and not trace["grounding_errors"]:
        print(f"Next step  {NEXT_STEP[d['decision']]}")
    t = trace["totals"]
    plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
    print(f"Run        {plural(t['model_calls'], 'model call')} | {plural(t['tool_calls'], 'tool call')} | "
          f"{t['input_tokens'] + t['output_tokens']:,} tokens | {t['latency_ms'] / 1000:.1f} s")
    print(f"Trace      {trace['trace_file']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for claim_id in sys.argv[1:]:
        show(run_claim(claim_id))
