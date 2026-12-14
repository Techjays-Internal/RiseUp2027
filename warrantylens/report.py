"""Plain-language wording shared by the command-line report and the web UI."""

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
    "TOOL_UNAVAILABLE": "A lookup failed, so the claim needs a person to check it",
}

NEXT_STEP = {
    "RECOVER": "Review the drafted recovery claim and approve it. Nothing has been sent.",
    "NO_RECOVERY": "No recovery to raise for this claim.",
    "NEEDS_INFO": "A person needs to review this claim and add the missing information.",
}


def rs(n) -> str:
    return f"Rs {n:,}"


def facts(tool: str, r) -> list[str]:
    """Plain-language summary of what a tool returned. Never raises: an odd result is shown as odd, not crashed on."""
    try:
        return _facts(tool, r)
    except (KeyError, TypeError, ValueError, AttributeError):
        keys = ", ".join(sorted(r)) if isinstance(r, dict) else type(r).__name__
        return [f"Result in an unexpected format ({keys}), so it was not used"]


def _facts(tool: str, r) -> list[str]:
    if not isinstance(r, dict):
        return ["Unreadable result"]
    if r.get("ok") is False:
        return [f"{r.get('error')}: {r.get('message')}"]
    if tool == "get_claim":
        if not r.get("found"):
            return ["Claim ID not found in warranty records"]
        return [f"Vehicle {r['vehicle_id']} | part {r['part_number'] or 'missing on the claim'} | failed {r['failure_date']}",
                f"Mechanic note: \"{r['mechanic_note']}\"",
                f"Repair cost: parts {rs(r['parts_cost'])} + labour {rs(r['labour_cost'])}"]
    if tool == "get_vehicle_build":
        if not r.get("found"):
            return [f"Vehicle {r.get('vehicle_id')} not found"]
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
        if s == "VEHICLE_NOT_FOUND":
            return [f"{r['part_number']} {r['component']} | supplier {r['supplier']} | vehicle {r['vehicle_id']} not on file, "
                    "so the warranty window cannot be checked"]
        if s == "NO_CONTRACT":
            return [f"{r['part_number']} {r['component']} | supplier {r['supplier']} | no contract on file"]
        lines = [f"{r['part_number']} {r['component']} | supplier {r['supplier']} | {r['coverage_months']}-month contract",
                 f"Sold {r['sale_date']}, failed {r['failure_date']} ({r['months_in_service']} months in service), "
                 f"window ends {r['window_end']}"]
        if s == "OUTSIDE_WINDOW":
            return lines + ["Outside the warranty window"]
        labour = min(r["labour_cost"], r["labour_cap"])
        capped = f" (capped from {rs(r['labour_cost'])})" if labour < r["labour_cost"] else ""
        return lines + [f"Inside the window. Owed: parts {rs(r['parts_cost'])} + labour {rs(labour)}{capped} "
                        f"= {rs(r['amount_owed'])}"]
    return []
