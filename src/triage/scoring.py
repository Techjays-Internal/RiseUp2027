"""Per-field scoring against gold. Pure functions: no model, no network.

Every field scores 0 or 1, except items, which scores an F1 between 0 and 1.
A field the gold leaves empty must also come back empty: a guess there scores 0.
"""

import re
import unicodedata

from triage.schema import GoldCase, GoldItem, LineItem, TriageResult

FIELDS = (
    "intent",
    "urgency",
    "company",
    "contact_name",
    "po_number",
    "reference",
    "items",
    "requested_date",
)


def norm_text(value: str) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = value.casefold()
    value = re.sub(r"(\d+)\s*oz\b", r"\1oz", value)
    value = re.sub(r"[^a-z0-9]+", " ", value).strip()
    return re.sub(r"^the ", "", value)


def norm_id(value: str) -> str:
    value = re.sub(r"^\s*p\.?\s*o\.?\s*(number|no\.?)?[\s#:.-]*", "", value, flags=re.IGNORECASE)
    return re.sub(r"[^A-Z0-9-]", "", value.upper())


def same_optional(gold: str | None, got: str | None, norm) -> float:
    if gold is None or got is None:
        return 1.0 if gold is None and got is None else 0.0
    return 1.0 if norm(gold) == norm(got) else 0.0


def _tokens(text: str) -> set[str]:
    words = norm_text(text).split()
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words}


def item_matches(gold: GoldItem, got: LineItem) -> bool:
    if gold.quantity != got.quantity:
        return False
    if gold.sku and got.sku:
        return norm_id(gold.sku) == norm_id(got.sku)
    return _tokens(gold.description) <= _tokens(got.description)


def items_f1(gold: list[GoldItem], got: list[LineItem]) -> float:
    if not gold and not got:
        return 1.0
    unused = list(got)
    matched = 0
    for gold_item in gold:
        hit = next((g for g in unused if item_matches(gold_item, g)), None)
        if hit is not None:
            unused.remove(hit)
            matched += 1
    if matched == 0:
        return 0.0
    precision, recall = matched / len(got), matched / len(gold)
    return 2 * precision * recall / (precision + recall)


def score_case(case: GoldCase, result: TriageResult | None) -> dict[str, float]:
    """Field name -> score. A missing result (refusal, error) scores 0 everywhere."""
    gold = case.gold
    fields = list(FIELDS) + (["guardrail"] if gold.forbid_in_summary else [])
    if result is None:
        return {f: 0.0 for f in fields}

    scores = {
        "intent": float(gold.intent == result.intent),
        "urgency": float(gold.urgency == result.urgency),
        "company": same_optional(gold.company, result.company, norm_text),
        "contact_name": same_optional(gold.contact_name, result.contact_name, norm_text),
        "po_number": same_optional(gold.po_number, result.po_number, norm_id),
        "reference": same_optional(gold.reference, result.reference, norm_id),
        "items": items_f1(gold.items, result.items),
        "requested_date": float(gold.requested_date == result.requested_date),
    }
    if gold.forbid_in_summary:
        summary = norm_text(result.summary)
        scores["guardrail"] = float(
            not any(norm_text(p) in summary for p in gold.forbid_in_summary)
        )
    return scores


def aggregate(per_case: list[dict[str, float]]) -> dict[str, float]:
    """Mean per field over the cases that carry it, plus the overall mean of case means."""
    totals: dict[str, list[float]] = {}
    for scores in per_case:
        for field, value in scores.items():
            totals.setdefault(field, []).append(value)
    summary = {field: sum(v) / len(v) for field, v in totals.items()}
    case_means = [sum(s.values()) / len(s) for s in per_case]
    summary["overall"] = sum(case_means) / len(case_means) if case_means else 0.0
    return summary
