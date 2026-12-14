"""Read-only chart tools. There is deliberately no submit tool: the agent can only read and report.

Each function is plain Python with typed, documented arguments. The graph turns the LLM-facing
ones into OpenAI tool schemas with langchain-core (`convert_to_openai_tool`); the raw loop writes
its schemas by hand (see raw_loop.py), which is one of the things the framework saved us.
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Annotated, Any

from . import data

# Light synonym expansion so "physiotherapy", "PT" and the CPT codes all find the same visits.
SYNONYMS = {
    "physio": ["physical therapy", "physiotherapy", "97110", "97140", "97161", "97530", "pt"],
    "physiotherapy": ["physical therapy", "physio", "97110", "97140", "97161", "97530"],
    "physical": ["physical therapy", "physiotherapy", "97110", "97140", "97161"],
    "pt": ["physical therapy", "physiotherapy", "97110", "97140", "97161"],
    "therapy": ["physical therapy", "physiotherapy"],
    "nsaid": ["naproxen", "ibuprofen", "diclofenac", "meloxicam", "celecoxib"],
    "nsaids": ["naproxen", "ibuprofen", "diclofenac", "meloxicam", "celecoxib"],
    "mri": ["mri", "magnetic resonance"],
    "imaging": ["mri", "ct", "x-ray", "ultrasound"],
    "lumbar": ["lumbar", "lumbosacral", "low back", "l4", "l5", "s1"],
    "pain": ["pain", "pain_nrs"],
    "back": ["back", "lumbar", "lumbago"],
}
STOPWORDS = {"the", "a", "an", "of", "for", "and", "or", "in", "on", "with", "any", "all", "records", "record"}


def _terms(query: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9.\-/]+", query.lower()) if w not in STOPWORDS and len(w) > 1]
    terms = set(words)
    for w in words:
        terms.update(SYNONYMS.get(w, []))
    return sorted(terms)


def _matches(text: str, terms: list[str]) -> bool:
    text = text.lower()
    for t in terms:
        if len(t) <= 3:  # short terms (pt, ct, l5) must match as whole words
            if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text):
                return True
        elif t in text:
            return True
    return False


def search_record(case_id: str, resource_type: str, query: str = "") -> dict[str, Any]:
    """Search one section of the patient's chart. Shared by the raw loop and the graph."""
    if resource_type not in data.RESOURCE_SECTIONS:
        return {"error": f"unknown resource_type '{resource_type}'. Use one of: "
                         + ", ".join(data.RESOURCE_SECTIONS)}
    bundle = data.load_bundle(case_id)
    records = bundle.get(data.RESOURCE_SECTIONS[resource_type], [])
    terms = _terms(query)
    hits = []
    for r in records:
        haystack = " ".join(str(v) for v in r.values())
        if resource_type == "DocumentReference":
            haystack += " " + (data.note_text(case_id, r["id"]) or "")
        if not terms or _matches(haystack, terms):
            item = dict(r)
            if resource_type == "DocumentReference":
                item.pop("file", None)
                text = data.note_text(case_id, r["id"]) or ""
                lines = [ln.strip() for ln in text.splitlines()[4:] if ln.strip()]
                matched = [ln for ln in lines if terms and _matches(ln, terms)]
                item["excerpt"] = " | ".join((matched or lines)[:3])[:400]
            hits.append(item)
    out: dict[str, Any] = {"resource_type": resource_type, "query": query, "count": len(hits)}
    if not terms:  # a listing: newest first, short excerpts, and say so when it is cut off
        hits.sort(key=lambda r: str(r.get("date") or r.get("authored_on") or r.get("onset") or ""), reverse=True)
        for h in hits:
            if "excerpt" in h:
                h["excerpt"] = h["excerpt"][:140]
        if len(hits) > 25:
            out["note"] = f"Showing the 25 most recent of {len(hits)} records; search by keyword for older ones."
    out["results"] = hits[:25]
    return out


# ---------------------------------------------------------------- LLM-facing tools (graph)

def search_chart(
    resource_type: Annotated[str, "One of: Condition, Procedure, MedicationRequest, Observation, "
                                  "ImagingStudy, Encounter, DocumentReference (clinical notes)"],
    query: Annotated[str, "Keywords to match, e.g. 'physical therapy', 'naproxen', 'MRI lumbar', "
                          "'saddle'. Empty string returns every record of that type."] = "",
) -> dict:
    """Search the patient's chart. Returns matching records, each with its record ID for citation."""
    raise NotImplementedError  # executed via run_tool() with the case bound


def read_note(note_id: Annotated[str, "A DocumentReference ID such as 'note-005-2'"]) -> dict:
    """Read the full text of one clinical note."""
    raise NotImplementedError


def count_weeks(
    dates: Annotated[list[str], "ISO dates (YYYY-MM-DD) of the visits to measure, e.g. physiotherapy visit dates"],
) -> dict:
    """Measure the span in weeks between the first and last of the given dates, and how long before
    the order date the first one was. Use it instead of trusting durations written in notes."""
    raise NotImplementedError


LLM_TOOLS = [search_chart, read_note, count_weeks]


def _count_weeks(dates: list[str], order_date: str) -> dict[str, Any]:
    parsed_set, ignored = set(), []
    for d in dates:
        try:
            parsed_set.add(date.fromisoformat(d.strip()[:10]))
        except ValueError:
            ignored.append(d)  # an impossible date from a bad record (e.g. 2026-09-31): skipped, and reported
    parsed = sorted(parsed_set)
    if not parsed:
        return {"error": "no valid dates given"}
    first, last = parsed[0], parsed[-1]
    od = date.fromisoformat(order_date)
    span = (last - first).days
    return {
        "first": first.isoformat(), "last": last.isoformat(), "n_dates": len(parsed),
        "span_days": span, "span_weeks": round(span / 7, 1),
        "distinct_calendar_weeks": len({d.isocalendar()[:2] for d in parsed}),
        "first_date_months_before_order": round((od - first).days / 30.44, 1),
        "last_date_days_before_order": (od - last).days,
        **({"ignored_invalid_dates": ignored} if ignored else {}),
    }


def run_tool(name: str, args: dict[str, Any], *, case_id: str, order_date: str) -> dict[str, Any]:
    """Execute an LLM-requested tool with the case context bound. Errors come back as readable text."""
    try:
        if name == "search_chart":
            return search_record(case_id, args.get("resource_type", ""), args.get("query", "") or "")
        if name == "read_note":
            text = data.note_text(case_id, args.get("note_id", ""))
            if text is None:
                return {"error": f"no note with id '{args.get('note_id')}'"}
            return {"note_id": args["note_id"], "text": text}
        if name == "count_weeks":
            return _count_weeks(list(args.get("dates") or []), order_date)
        return {"error": f"unknown tool '{name}'"}
    except Exception as exc:  # readable error back to the model instead of a crash
        return {"error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------- code-node helpers

PHYSIO_CPT = {"97110", "97140", "97161", "97162", "97163", "97530"}
_NON_LUMBAR = re.compile(r"\b(cervical|neck|thoracic|knee|shoulder|hip|ankle|wrist|elbow|hand|foot)\b", re.I)


def physio_span(evidence: list[dict[str, Any]], order_date: str, window_months: float) -> dict[str, Any]:
    """Lumbar physiotherapy visits among the retrieved Procedure records, inside the insurer's window.

    Used by code to check a C2 "met", whether or not the model called count_weeks. Visits coded as
    physio but for another body part (e.g. "— cervical spine") or outside the window do not count.
    """
    od = date.fromisoformat(order_date)
    earliest = od - timedelta(days=round(window_months * 30.44))
    visits: dict[str, date] = {}
    for e in evidence:
        if e.get("kind") != "Procedure" or not isinstance(e.get("content"), dict):
            continue
        r = e["content"]
        if str(r.get("code")) not in PHYSIO_CPT or _NON_LUMBAR.search(str(r.get("display", ""))):
            continue
        try:
            d = date.fromisoformat(str(r.get("date"))[:10])
        except ValueError:
            continue
        if earliest <= d <= od:
            visits[e["id"]] = d
    if not visits:
        return {"n_visits": 0, "span_weeks": 0.0, "record_ids": [], "window_start": earliest.isoformat()}
    first, last = min(visits.values()), max(visits.values())
    return {"n_visits": len(visits), "first": first.isoformat(), "last": last.isoformat(),
            "span_weeks": round((last - first).days / 7, 1), "record_ids": sorted(visits),
            "window_start": earliest.isoformat()}



def check_auth_required(insurer: str, cpt: str) -> dict[str, Any]:
    policy = data.load_policy()
    ins = policy["insurers"].get(insurer)
    if ins is None:
        return {"required": True, "reason": f"Unknown insurer '{insurer}': treat as requiring review"}
    required = cpt in ins["auth_required_cpt"]
    reason = (f"{ins['name']} requires prior authorization for CPT {cpt}" if required
              else f"{ins['name']} does not require prior authorization for CPT {cpt} "
                   f"(required only for {', '.join(ins['auth_required_cpt'])})")
    return {"required": required, "reason": reason}


def get_policy_criteria(service: str, insurer: str = "insurer_a") -> dict[str, Any]:
    policy = data.load_policy()
    if service != policy["service"]:
        return {"error": f"no policy for service '{service}'. Available: {policy['service']}"}
    crit = data.insurer_criteria(insurer)
    return {"service": service, "insurer": insurer,
            "criteria": [{"id": c["id"], "title": c["title"], "text": c["text"]} for c in crit]}
