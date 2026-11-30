"""Cheapest-mix decision: for every requested item, fill the quantity from the lowest unit
prices across all sellers' validated quotes (splitting across shops when needed).

Deterministic on purpose - the money decision is computed, not generated.
"""

from __future__ import annotations

from app.schemas.procurement import Decision, DecisionLine, PurchaseLine
from app.utils.marketplace_parse import norm_key


def decide(lines: list[PurchaseLine], quotes: list[dict]) -> Decision:
    """`quotes` = [{seller_id, seller_name, lines: [QuoteLine as dict]}]."""
    by_item: dict[str, list[dict]] = {}
    for q in quotes:
        for ql in q["lines"]:
            by_item.setdefault(norm_key(ql["request_item"]), []).append(
                {**ql, "seller_id": q["seller_id"], "seller_name": q["seller_name"]}
            )

    chosen: list[DecisionLine] = []
    unfilled: list[dict] = []
    total = baseline = 0.0

    for line in lines:
        offers = sorted(by_item.get(norm_key(line.item), []), key=lambda o: (o["unit_price"], -o["quantity"]))
        if not offers:
            unfilled.append({"item": line.item, "quantity_missing": line.quantity, "reason": "No seller quoted this item."})
            continue
        avg_price = sum(o["unit_price"] for o in offers) / len(offers)
        need = line.quantity
        for o in offers:
            if need <= 0:
                break
            take = min(need, o["quantity"])
            if take <= 0:
                continue
            line_total = round(take * o["unit_price"], 2)
            chosen.append(
                DecisionLine(
                    item=line.item,
                    quantity=take,
                    seller_id=o["seller_id"],
                    seller_name=o["seller_name"],
                    product=o["product"],
                    catalog_item_id=o["catalog_item_id"],
                    unit=o.get("unit") or line.unit,
                    unit_price=o["unit_price"],
                    line_total=line_total,
                    alternatives=[
                        {"seller_name": a["seller_name"], "unit_price": a["unit_price"], "quantity": a["quantity"]}
                        for a in offers
                        if a is not o
                    ][:5],
                )
            )
            total += line_total
            baseline += take * avg_price
            need -= take
        if need > 0:
            unfilled.append({"item": line.item, "quantity_missing": round(need, 3), "reason": "Not enough stock across sellers."})

    total = round(total, 2)
    baseline = round(baseline, 2)
    return Decision(
        lines=chosen,
        unfilled=unfilled,
        total=total,
        baseline_total=baseline if chosen else None,
        savings=round(baseline - total, 2) if chosen else None,
    )


def rationale(decision: Decision, seller_count: int) -> str:
    if not decision.lines:
        return "No seller could supply any item on the list, so no orders were placed."
    shops = len({l.seller_id for l in decision.lines})
    pct = (decision.savings / decision.baseline_total * 100) if decision.baseline_total else 0
    text = (
        f"Compared quotes from {seller_count} seller(s) and bought each item at the lowest price, "
        f"splitting the order across {shops} shop(s). Total {decision.total:,.2f}, "
        f"{decision.savings:,.2f} ({pct:.0f}%) less than paying the average quoted price."
    )
    if decision.unfilled:
        text += f" {len(decision.unfilled)} item(s) couldn't be fully sourced."
    return text
