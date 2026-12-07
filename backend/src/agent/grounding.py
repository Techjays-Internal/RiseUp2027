"""Warn-only answer grounding check (Week 2 Day 4).

After a completed run, the financial figures in the final answer are compared with the values the
tools returned in the same run. The answer is never changed or blocked; the result goes to the
trace (summary.grounding) and the log. This is a heuristic, not a proof that the answer is correct.

Figures checked
- Money amounts: numbers with a currency marker (₹, Rs, INR) or bare decimals with 2+ decimal places,
  in text that talks about NAV/price. Compared with NAV and closing-price fields.
- Percentages ("3.48%", "3.5 percent", "1.9 percentage points") in text that talks about returns or
  changes. Compared with return_pct, cagr_pct and return_spread_pct_points.
- Dates (ISO, "15 Dec 2026", "Dec 15, 2026"). Verified if they occur in the evidence; otherwise
  unverifiable (a date is never reported as a mismatch).
Ignored: plain integers (years, scheme codes, counts, list numbers, trading days), numbers with units
such as "4.5 years", and anything in a line that reads like an example ("for example", "suppose").

Matching
- A figure with d decimals matches an evidence value v if it equals v rounded half-up, rounded
  half-even or truncated to d decimals, so "1,192.76", "1192.8" and "₹1,193" all match 1192.76200.
- Percentages without an explicit minus are compared by magnitude ("fell 2.1%" vs -2.1).
- Association: the fund or stock named in the same sentence/row (scheme name, scheme code or symbol),
  else a section heading in the 3 preceding lines that names one, else the only entity in the run. Values that are not tied
  to one fund (e.g. a comparison's spread) can match any figure.

Statuses
- verified: matches a value of the associated entity (or any entity when the association is unknown).
- potential_mismatch: tied to an entity that has evidence of that kind, but matches none of its
  values (also noted when it matches a different entity's value instead).
  A potential mismatch is "confirmed" only under the strict rule in _confirmed() (NAV/price figures
  only); the graph acts on confirmed mismatches when GROUNDING_POLICY=block_confirmed.
- unverifiable: no evidence of that kind, ambiguous association, round money amounts that may be
  examples, or no financial context.
"""

import re
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, InvalidOperation

MONEY_FIELDS = {"latest_nav", "start_nav", "end_nav", "highest_nav", "lowest_nav", "nav",
                "latest_close", "start_close", "end_close", "highest_close", "lowest_close", "close"}
PERCENT_FIELDS = {"return_pct", "cagr_pct", "return_spread_pct_points"}
ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_MONTH = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DMY = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s\-]+{_MONTH}[\s\-,]+(\d{{4}})\b", re.IGNORECASE)
MDY = re.compile(rf"\b{_MONTH}\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.IGNORECASE)
PERCENT = re.compile(r"(?<![\w.])([+\-−]?\d[\d,]*(?:\.\d+)?)\s*(%|percent(?:age points?)?\b|per cent\b|pp\b)",
                     re.IGNORECASE)
MONEY = re.compile(r"(₹|\bRs\.?|\bINR)\s*([+\-]?\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)
BARE_DECIMAL = re.compile(r"(?<![\w.₹,])(\d{1,3}(?:,\d{2,3})*\.\d{2,}|\d+\.\d{2,})(?!\w|\.\d|\s*(?:%|percent|years?|yrs?|"
                          r"months?|days?|x\b|times|lakh|crore|cr\b|k\b|mn\b|bn\b))", re.IGNORECASE)
MONEY_CONTEXT = ("nav", "price", "close", "closed", "closing", "₹", "rs", "inr", "high", "low", "traded", "value")
PERCENT_CONTEXT = ("return", "gain", "cagr", "growth", "grew", "rose", "rise", "fell", "fall", "drop", "declin",
                   "up", "down", "change", "perform", "spread", "higher", "lower", "ahead", "behind", "difference",
                   "annuali", "beat", "lagged", "percentage point")
EXAMPLE_MARKERS = ("for example", "e.g.", "for instance", "example", "suppose", "hypothetical", "illustrat",
                   "if you invest", "say you")
MAX_ITEMS = 40


def _decimal(value) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return Decimal(str(value).replace(",", "").replace("−", "-"))
    except (InvalidOperation, ValueError):
        return None


def _entity_of(node: dict, parent: dict | None) -> dict | None:
    if "scheme_code" in node and isinstance(node.get("scheme_code"), int):
        return {"id": str(node["scheme_code"]), "name": node.get("scheme_name"), "symbol": None}
    if isinstance(node.get("symbol"), str):
        return {"id": node["symbol"], "name": None, "symbol": node["symbol"]}
    return parent


def extract_evidence(tool_calls: list) -> dict:
    """Financial values and dates from successful tool results of this run."""
    values, dates, entities = [], set(), {}

    def walk(node, entity, tool, path):
        if isinstance(node, dict):
            entity = _entity_of(node, entity)
            if entity:
                entities.setdefault(entity["id"], entity)
            for key, item in node.items():
                field_path = f"{path}.{key}" if path else key
                if key in MONEY_FIELDS or key in PERCENT_FIELDS:
                    number = _decimal(item)
                    if number is not None:
                        values.append({"kind": "money" if key in MONEY_FIELDS else "percent", "value": number,
                                       "field": field_path, "tool": tool,
                                       "entity": entity["id"] if entity and key != "return_spread_pct_points" else None})
                elif isinstance(item, str) and ISO_DATE.fullmatch(item):
                    dates.add(item)
                else:
                    walk(item, entity, tool, field_path)
        elif isinstance(node, list):
            for index, item in enumerate(node):
                walk(item, entity, tool, f"{path}[{index}]")

    for call in tool_calls:
        status = call.get("status") if isinstance(call, dict) else getattr(call, "status", None)
        result = call.get("result") if isinstance(call, dict) else getattr(call, "result", None)
        name = call.get("name") if isinstance(call, dict) else getattr(call, "name", None)
        if status == "ok" and isinstance(result, dict) and result.get("ok"):
            data = result.get("data")
            if isinstance(data, dict) and "results" in data and "query" in data:
                continue  # search results: names and codes only, no figures
            walk(data, None, name, "")
    return {"values": values, "dates": dates, "entities": entities}


def _entity_patterns(entity: dict) -> list[re.Pattern]:
    patterns = [re.compile(rf"(?<!\d){re.escape(entity['id'])}(?!\d)", re.IGNORECASE)]
    if entity.get("symbol"):
        base = entity["symbol"].split(".")[0]
        patterns.append(re.compile(rf"\b{re.escape(base)}\b", re.IGNORECASE))
    name = entity.get("name")
    if name:
        core = re.split(r"\s+-\s+", name)[0]
        core = re.sub(r"\b(fund|scheme|plan|growth|option|direct|regular)\b", " ", core, flags=re.IGNORECASE)
        words = [w for w in re.findall(r"[A-Za-z0-9&]+", core)]
        if len(words) >= 2:
            patterns.append(re.compile(r"\b" + r"[\s\-]+".join(re.escape(w) for w in words[:3]) + r"\b",
                                       re.IGNORECASE))
            if len(words) > 2:
                patterns.append(re.compile(r"\b" + r"[\s\-]+".join(re.escape(w) for w in words[:2]) + r"\b",
                                           re.IGNORECASE))
    return patterns


def _rounds_to(figure: Decimal, decimals: int, value: Decimal) -> bool:
    quantum = Decimal(1).scaleb(-decimals)
    return any(value.quantize(quantum, rounding=mode) == figure for mode in (ROUND_HALF_UP, ROUND_HALF_EVEN, ROUND_DOWN))


def _matches(figure: Decimal, decimals: int, value: Decimal, by_magnitude: bool) -> bool:
    if by_magnitude:
        return _rounds_to(abs(figure), decimals, abs(value))
    return _rounds_to(figure, decimals, value)


def _segments(answer: str) -> list[tuple[int, str]]:
    """(line index, segment text): lines split into sentences/table cells keep their line index."""
    out = []
    for index, line in enumerate(answer.splitlines()):
        for part in re.split(r"(?<=[a-z\)\]])\.\s+(?=[A-Z*])|;\s+", line):
            if part.strip():
                out.append((index, part))
    return out


def _parse_dates(text: str) -> list[tuple[str, tuple[int, int]]]:
    found = []
    for m in ISO_DATE.finditer(text):
        found.append((m.group(0), m.span()))
    for m in DMY.finditer(text):
        found.append((f"{int(m.group(3)):04d}-{MONTHS[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}", m.span()))
    for m in MDY.finditer(text):
        found.append((f"{int(m.group(3)):04d}-{MONTHS[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}", m.span()))
    return found


def _is_heading(line: str) -> bool:
    text = line.strip()
    return (text.startswith("#") or text.endswith(":") or text.endswith(":**")
            or bool(re.fullmatch(r"\*\*[^*]+\*\*:?", text)))


def _table_header(lines: list[str], index: int) -> str:
    """For a markdown table row, the table's header row (gives the row's figures their context)."""
    if not lines[index].lstrip().startswith("|"):
        return ""
    start = index
    while start > 0 and lines[start - 1].lstrip().startswith("|"):
        start -= 1
    return lines[start] if start != index else ""


NAV_PRICE_WORDS = re.compile(r"\b(nav|navs|price|prices|close|closed|closing)\b")


def _confirmed(kind: str, association: str | None, entities: set, decimals: int, context: str) -> bool:
    """A potential mismatch strict enough to act on (Week 2 Day 5, GROUNDING_POLICY=block_confirmed).

    Only a NAV or price figure that
    - is written precisely (2+ decimals, so it is not a rounded or illustrative amount),
    - is in a sentence or table row that says NAV/price/close (row context includes the table header),
    - names exactly one fund or stock in that same sentence or row (not a nearby heading or a guess),
    - and matches none of that entity's values after rounding or truncation.
    Percentages, dates and every other figure are never confirmed: return periods, CAGR vs return and
    sign wording make their association less certain.
    """
    return (kind == "money" and association == "same_sentence" and len(entities) == 1 and decimals >= 2
            and bool(NAV_PRICE_WORDS.search(context)))


def check_answer(answer: str, tool_calls: list) -> dict:
    evidence = extract_evidence(tool_calls)
    entities = evidence["entities"]
    patterns = {eid: _entity_patterns(e) for eid, e in entities.items()}
    lines = answer.splitlines()

    def named(text: str) -> set[str]:
        return {eid for eid, pats in patterns.items() if any(p.search(text) for p in pats)}

    items = []
    for line_index, segment in _segments(answer):
        lowered = (segment + " " + _table_header(lines, line_index)).lower()
        example = any(marker in lowered for marker in EXAMPLE_MARKERS)
        masked = segment
        for iso, (start, end) in _parse_dates(segment):
            items.append({"text": segment[start:end], "kind": "date",
                          "status": "verified" if iso in evidence["dates"] else "unverifiable",
                          "reason": "date_in_evidence" if iso in evidence["dates"] else "date_not_in_evidence"})
            masked = masked[:start] + " " * (end - start) + masked[end:]

        figures = []
        for m in PERCENT.finditer(masked):
            figures.append(("percent", m.group(0), m.group(1), m.span()))
        taken = [span for *_, span in figures]
        for m in MONEY.finditer(masked):
            figures.append(("money", m.group(0), m.group(2), m.span()))
            taken.append(m.span())
        for m in BARE_DECIMAL.finditer(masked):
            if not any(s <= m.start() < e for s, e in taken):
                figures.append(("money", m.group(0), m.group(1), m.span()))
        if not figures:
            continue

        segment_entities = named(segment)
        association = "same_sentence" if segment_entities else None
        if not segment_entities:
            # a section heading in the 3 lines above ("**HDFC Large Cap Fund**", "### X", "X:") names the entity
            for back in range(line_index - 1, max(-1, line_index - 4), -1):
                found = named(lines[back]) if back >= 0 else set()
                if found:
                    if len(found) == 1 and _is_heading(lines[back]):
                        segment_entities, association = found, "section_heading"
                    break
        if not segment_entities and len(entities) == 1:
            segment_entities, association = set(entities), "only_entity"

        for kind, text, raw, _ in figures:
            item = {"text": text.strip(), "kind": "nav_or_price" if kind == "money" else "percentage"}
            items.append(item)
            figure = _decimal(raw)
            if figure is None:
                item.update(status="unverifiable", reason="unparsed")
                continue
            decimals = len(raw.split(".")[1]) if "." in raw else 0
            context = MONEY_CONTEXT if kind == "money" else PERCENT_CONTEXT
            has_currency = kind == "money" and not re.match(r"\d", text.strip())
            if example:
                item.update(status="unverifiable", reason="explanatory_example")
                continue
            if not has_currency and not any(word in lowered for word in context):
                item.update(status="unverifiable", reason="no_financial_context")
                continue
            pool = [v for v in evidence["values"] if v["kind"] == kind]
            if not pool:
                item.update(status="unverifiable", reason="no_evidence")
                continue
            by_magnitude = kind == "percent" and not raw.startswith(("-", "−"))
            hits = [v for v in pool if _matches(figure, decimals, v["value"], by_magnitude)]

            def hit_info(v):
                return {"tool": v["tool"], "field": v["field"], "entity": v["entity"], "value": str(v["value"])}

            if segment_entities:
                own = [v for v in hits if v["entity"] in segment_entities or v["entity"] is None]
                if own:
                    item.update(status="verified", association=association, matched=hit_info(own[0]))
                elif not any(v["entity"] in segment_entities for v in pool):
                    item.update(status="unverifiable", reason="entity_has_no_evidence_of_this_kind")
                elif kind == "money" and decimals == 0:
                    item.update(status="unverifiable", reason="round_amount")
                else:
                    item.update(status="potential_mismatch", association=association,
                                entities=sorted(segment_entities),
                                reason="matches_other_entity" if hits else "no_matching_value",
                                confirmed=_confirmed(kind, association, segment_entities, decimals, lowered),
                                **({"matched_other": hit_info(hits[0])} if hits else {}))
            elif hits:
                item.update(status="verified", association="unknown_entity", matched=hit_info(hits[0]))
            else:
                item.update(status="unverifiable", reason="ambiguous_association")

    counts = {status: sum(1 for i in items if i.get("status") == status)
              for status in ("verified", "potential_mismatch", "unverifiable")}
    counts["confirmed_mismatch"] = sum(1 for i in items if i.get("confirmed"))
    return {
        "status": "checked",
        "method": "heuristic: figures in the answer compared with this run's tool results; "
                  "not a full factual verification",
        "evidence_values": len(evidence["values"]),
        "figures_checked": len(items),
        **counts,
        "items": items[:MAX_ITEMS],
        **({"items_omitted": len(items) - MAX_ITEMS} if len(items) > MAX_ITEMS else {}),
    }


def skipped(reason: str) -> dict:
    return {"status": "skipped", "reason": reason, "figures_checked": 0, "verified": 0, "potential_mismatch": 0,
            "unverifiable": 0}
