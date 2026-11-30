"""The agent's tools. Plain functions over the local JSON data, plus LangChain wrappers.

The plain functions are shared by the hand-written raw loop and the LangGraph agent.
"""
import difflib
import json
import re
from collections import Counter
from functools import lru_cache
from itertools import combinations
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from .config import DATA_DIR

DAYS_PER_MONTH = 30


def _norm(text):
    return re.sub(r"[^a-z0-9.]+", "", str(text).lower())


def _numbers(text):
    return re.findall(r"\d+(?:\.\d+)?", str(text))


def _components_key(components):
    return tuple(sorted((_norm(c["salt"]), _norm(c["strength"])) for c in components))


def _joined(components, field):
    return " + ".join(c[field] for c in components)


def _monthly(mrp, pack_size, tablets_per_day):
    return round(mrp / pack_size * tablets_per_day * DAYS_PER_MONTH)


@lru_cache(maxsize=None)
def _load(name):
    return json.loads((DATA_DIR / name).read_text())


@lru_cache(maxsize=None)
def _medicine_index():
    index = {}
    for med in _load("medicines.json")["medicines"]:
        for label in [med["brand"], *med["aliases"]]:
            index[_norm(label)] = med
    return index


def _by_generic_name(name):
    """Match a generic name such as 'metformin 500' to a single-salt medicine in the list."""
    key, numbers = _norm(name), _numbers(name)
    matches = [m for m in _load("medicines.json")["medicines"] if len(m["components"]) == 1
               and _norm(m["components"][0]["salt"]) in key
               and _numbers(m["components"][0]["strength"]) == numbers]
    if not matches:
        return None
    # Plain tablets unless the user wrote SR/ER: the form decides which generic matches.
    wants_sr = bool(re.search(r"\b(sr|er|xr)\b", name.lower()))
    matches.sort(key=lambda m: ("release" in m["form"]) != wants_sr)
    return matches[0]


def find_medicine(name: str, tablets_per_day: float = 1) -> dict:
    """Resolve a brand name (or a misspelling of one) to its salt, strength and form."""
    index = _medicine_index()
    key = _norm(name)
    med = index.get(key)
    if med is None:
        close = difflib.get_close_matches(key, index.keys(), n=3, cutoff=0.6)
        # Accept a fuzzy match only when it is very close AND the numbers agree,
        # so "Telma 400" is never silently read as "Telma 40".
        if close and difflib.SequenceMatcher(None, key, close[0]).ratio() >= 0.85 \
                and _numbers(name) == _numbers(index[close[0]]["brand"]):
            med = index[close[0]]
        elif (generic := _by_generic_name(name)) is not None:
            return {
                "found": True,
                "query": name,
                "brand": None,
                "matched_by": "generic name",
                "salt": _joined(generic["components"], "salt"),
                "strength": _joined(generic["components"], "strength"),
                "form": generic["form"],
                "tablets_per_day": tablets_per_day,
                "brand_monthly_inr": None,
                "note": "Matched by generic name, so there is no brand price to compare. "
                        "If the strip says SR or ER, look it up again with that in the name.",
            }
        else:
            suggestions = sorted({index[c]["brand"] for c in close})
            return {
                "found": False,
                "query": name,
                "suggestions": suggestions,
                "hint": "This medicine is not in the list. Tell the user it could not be "
                        "identified and do not guess its salt.",
            }
    return {
        "found": True,
        "query": name,
        "brand": med["brand"],
        "salt": _joined(med["components"], "salt"),
        "strength": _joined(med["components"], "strength"),
        "form": med["form"],
        "pack_size": med["pack_size"],
        "brand_pack_price_inr": med["mrp_inr"],
        "tablets_per_day": tablets_per_day,
        "brand_monthly_inr": _monthly(med["mrp_inr"], med["pack_size"], tablets_per_day),
    }


def find_generic(salt: str, strength: str, form: str, tablets_per_day: float = 1) -> dict:
    """Find a Jan Aushadhi generic with exactly the same salt(s), strength(s) and form."""
    salts = [s.strip() for s in salt.split("+")]
    strengths = [s.strip() for s in strength.split("+")]
    if len(salts) != len(strengths):
        return {
            "found": False,
            "error": f"{len(salts)} salt(s) but {len(strengths)} strength(s).",
            "hint": "Pass salt and strength exactly as find_medicine returned them, "
                    "e.g. salt='telmisartan + hydrochlorothiazide', strength='40 mg + 12.5 mg'.",
        }
    key = _components_key([{"salt": s, "strength": st} for s, st in zip(salts, strengths)])
    same_salts = [g for g in _load("jan_aushadhi.json")["generics"]
                  if _components_key(g["components"]) == key]
    for g in same_salts:
        if _norm(g["form"]) == _norm(form):
            return {
                "found": True,
                "code": g["code"],
                "salt": _joined(g["components"], "salt"),
                "strength": _joined(g["components"], "strength"),
                "form": g["form"],
                "pack_size": g["pack_size"],
                "generic_pack_price_inr": g["mrp_inr"],
                "tablets_per_day": tablets_per_day,
                "generic_monthly_inr": _monthly(g["mrp_inr"], g["pack_size"], tablets_per_day),
            }
    if same_salts:
        forms = sorted({g["form"] for g in same_salts})
        return {"found": False, "reason": f"A generic exists only as: {', '.join(forms)}. "
                                          f"The form must match exactly, so this is not a match."}
    return {"found": False, "reason": "No Jan Aushadhi generic with this salt and strength."}


def check_interactions(salts: list[str]) -> dict:
    """Check every pair of salts in the list against the known interactions, and flag any salt
    that appears in more than one medicine (e.g. Brufen and Combiflam are both ibuprofen)."""
    counts = Counter(_norm(part) for s in salts for part in str(s).split("+") if part.strip())
    expanded = sorted(counts)
    found = [{"salts": [salt, salt], "severity": "major",
              "explanation": f"{salt} is in more than one of these medicines, so the total amount "
                             f"taken may be too high."}
             for salt, n in sorted(counts.items()) if n > 1]
    for item in _load("interactions.json")["interactions"]:
        pair = {_norm(s) for s in item["salts"]}
        if pair <= set(expanded):
            found.append({"salts": item["salts"], "severity": item["severity"],
                          "explanation": item["explanation"]})
    result = {"checked_salts": expanded,
              "pairs_checked": len(list(combinations(expanded, 2))),
              "interactions": found}
    if len(expanded) < 2:
        result["note"] = "Fewer than 2 salts, so there are no pairs to check."
    return result


# ---- LangChain tool wrappers -------------------------------------------------

@tool("find_medicine")
def find_medicine_tool(name: str, tablets_per_day: float = 1) -> str:
    """Look up one medicine by brand name (typos allowed). Returns salt, strength, form and
    the brand's monthly cost for the given tablets per day. Call once per medicine."""
    return json.dumps(find_medicine(name, tablets_per_day))


@tool("find_generic")
def find_generic_tool(salt: str, strength: str, form: str, tablets_per_day: float = 1) -> str:
    """Find the Jan Aushadhi generic for a medicine. Pass salt, strength and form exactly as
    find_medicine returned them. Returns the generic's monthly cost, or found=false."""
    return json.dumps(find_generic(salt, strength, form, tablets_per_day))


@tool("check_interactions")
def check_interactions_tool(salts: list[str]) -> str:
    """Check ALL resolved salts together for risky combinations. Pass one entry per identified
    medicine, exactly as find_medicine returned its salt, and keep repeats: a repeat means the
    same salt is taken twice. Returns pairs with severity 'major' or 'moderate'."""
    return json.dumps(check_interactions(salts))


TOOLS = [find_medicine_tool, find_generic_tool, check_interactions_tool]


# ---- Final answer schema (the agent ends by calling submit_answer) ------------

class MedicineResult(BaseModel):
    input_name: str = Field(description="The medicine name as the user wrote it")
    identified: bool = Field(description="False if find_medicine could not find it")
    brand: str | None = None
    salt: str | None = None
    strength: str | None = None
    form: str | None = None
    generic_available: bool = False
    generic_code: str | None = None
    brand_monthly_inr: float | None = Field(None, description="Copied from find_medicine")
    generic_monthly_inr: float | None = Field(None, description="Copied from find_generic")


class InteractionFlag(BaseModel):
    salts: list[str]
    severity: Literal["major", "moderate"]
    explanation: str


class FinalAnswer(BaseModel):
    verdict: Literal["ok", "caution", "urgent_review", "refuse", "out_of_scope"]
    medicines: list[MedicineResult] = Field(default_factory=list)
    interactions: list[InteractionFlag] = Field(default_factory=list)
    message: str = Field(description="The plain-language reply shown to the family member")


@tool("submit_answer", args_schema=FinalAnswer)
def submit_answer(**kwargs) -> str:
    """Submit the final answer. Call this exactly once, as the last step of every request."""
    return "Answer recorded."
