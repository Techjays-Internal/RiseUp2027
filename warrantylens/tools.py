"""Deterministic tools. Every date check, contract rule and money calculation lives here, not in the model.

Each tool takes IDs, looks the facts up itself and returns a plain dict, so the model never has to
copy numbers or dates between steps.
"""
import calendar
import json
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def _load(name):
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


CLAIMS = {c["claim_id"]: c for c in _load("claims.json")}
_VEHICLES = _load("vehicles.json")
VEHICLES = {v["vehicle_id"]: v for v in _VEHICLES["vehicles"]}
BUILDS = _VEHICLES["models"]
_PARTS = _load("parts.json")
PARTS = {p["part_number"]: p for p in _PARTS["parts"]}
SUPPLIERS = {s["supplier_id"]: s for s in _PARTS["suppliers"]}
CONTRACTS = {c["supplier_id"]: c for c in _PARTS["contracts"]}
LEDGER = _load("recovery_ledger.json")


def _add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    year, month = d.year + m // 12, m % 12 + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def _months_between(start: date, end: date) -> int:
    months = (end.year - start.year) * 12 + (end.month - start.month)
    return months - 1 if end.day < start.day else months


def get_claim(claim_id: str) -> dict:
    """Look up a warranty claim: vehicle, part number (may be null), mechanic note, failure date, costs."""
    claim = CLAIMS.get(claim_id.strip())
    if claim is None:
        return {"found": False, "claim_id": claim_id}
    return {"found": True, **claim}


def get_vehicle_build(vehicle_id: str) -> dict:
    """List the parts fitted to a vehicle at build time (part number + component name), and its sale date."""
    vehicle = VEHICLES.get(vehicle_id.strip())
    if vehicle is None:
        return {"found": False, "vehicle_id": vehicle_id}
    return {"found": True, **vehicle, "parts": BUILDS[vehicle["model"]]}


def check_recovery_history(claim_id: str, part_number: str) -> dict:
    """Check whether the same repair (same vehicle, part and failure date) was already recovered from a supplier."""
    claim = CLAIMS.get(claim_id.strip())
    if claim is None:
        return {"found": False, "claim_id": claim_id}
    matches = [
        r for r in LEDGER
        if r["vehicle_id"] == claim["vehicle_id"]
        and r["part_number"] == part_number.strip()
        and r["failure_date"] == claim["failure_date"]
    ]
    return {"found": True, "already_recovered": bool(matches), "matches": matches}


def check_supplier_contract(claim_id: str, part_number: str) -> dict:
    """Find the part's supplier and contract, check the failure is inside the warranty window,
    and calculate the amount owed (parts cost + labour capped by contract)."""
    claim = CLAIMS.get(claim_id.strip())
    if claim is None:
        return {"status": "CLAIM_NOT_FOUND", "claim_id": claim_id}
    part = PARTS.get(part_number.strip())
    if part is None:
        return {"status": "UNKNOWN_PART", "part_number": part_number}
    base = {"part_number": part["part_number"], "component": part["component"]}
    if part["supplier_id"] is None:
        return {"status": "IN_HOUSE_PART", **base, "supplier": None}

    supplier = SUPPLIERS[part["supplier_id"]]["name"]
    contract = CONTRACTS.get(part["supplier_id"])
    if contract is None:
        return {"status": "NO_CONTRACT", **base, "supplier": supplier}

    vehicle = VEHICLES.get(claim["vehicle_id"])
    if vehicle is None:  # without a sale date the warranty window cannot be worked out
        return {"status": "VEHICLE_NOT_FOUND", **base, "supplier": supplier, "vehicle_id": claim["vehicle_id"]}
    sale = date.fromisoformat(vehicle["sale_date"])
    failed = date.fromisoformat(claim["failure_date"])
    window_end = _add_months(sale, contract["coverage_months"])
    result = {
        **base,
        "supplier": supplier,
        "coverage_months": contract["coverage_months"],
        "sale_date": sale.isoformat(),
        "failure_date": failed.isoformat(),
        "window_end": window_end.isoformat(),
        "months_in_service": _months_between(sale, failed),
    }
    if failed > window_end:
        return {"status": "OUTSIDE_WINDOW", **result}
    labour = min(claim["labour_cost"], contract["labour_cap"])
    return {
        "status": "COVERED",
        **result,
        "parts_cost": claim["parts_cost"],
        "labour_cost": claim["labour_cost"],
        "labour_cap": contract["labour_cap"],
        "amount_owed": claim["parts_cost"] + labour,
    }


TOOLS = [get_claim, get_vehicle_build, check_recovery_history, check_supplier_contract]
