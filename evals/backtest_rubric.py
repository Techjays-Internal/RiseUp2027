"""Back-test the CRM side of the rubric (no LLM, no cost) against LeadForge's real label.

Asks "are the CRM points any good?" separately from "does the agent read messages well?".
Only the CRM-side parts can be tested: historical leads have no inbound message, so intent
and service fit are 0 here.

Two caveats, both stated in the output:
  * LeadForge simulates a product company, so the label is "bought the product", not "signed a
    services engagement". Treat the result as a sanity check, not as validation.
  * Past deals are invented (scripts/build_data.py) and carry no information about the label,
    so the relationship part is shown with and without them.

  uv run python -m evals.backtest_rubric
"""

from __future__ import annotations

import pandas as pd

from qualifier import rubric
from qualifier.config import DATA_DIR


def auc(scores: pd.Series, labels: pd.Series) -> float:
    ranks = scores.rank()
    pos = labels.astype(bool)
    n_pos, n_neg = pos.sum(), (~pos).sum()
    return float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def main() -> None:
    df = pd.read_csv(DATA_DIR / "crm_leads.csv")
    df = df[df["split"] == "test"].copy()
    deals = pd.read_csv(DATA_DIR / "deals.csv")
    won = deals[deals["result"] == "won"].groupby("account_id").size()
    df["won_deals"] = df["account_id"].map(won).fillna(0).astype(int)

    recs = df.to_dict("records")
    df["relationship"] = [rubric.relationship(r, r["won_deals"]) for r in recs]
    df["relationship_no_deals"] = [rubric.relationship(r, 0) for r in recs]
    df["authority"] = [rubric.authority(r) for r in recs]
    df["ability_to_pay"] = [rubric.ability_to_pay(r) for r in recs]
    df["crm_score"] = df[["relationship", "authority", "ability_to_pay"]].sum(axis=1)
    y = df["converted_within_90_days"]

    print(f"LeadForge test split: {len(df)} contacts, base conversion rate {y.mean():.1%}")
    print(f"AUC  crm_score (relationship + authority + ability to pay, max 45): {auc(df['crm_score'], y):.3f}")
    for part in ("relationship", "relationship_no_deals", "authority", "ability_to_pay"):
        print(f"AUC  {part:22}: {auc(df[part], y):.3f}")
    df["band"] = pd.cut(df["crm_score"], [-1, 14, 24, 45], labels=["<15", "15-24", "25+"])
    print("\nConversion rate by CRM-score band:")
    print(df.groupby("band", observed=True)["converted_within_90_days"].agg(leads="count", conversion="mean").round(3).to_string())
    print("\nReference: LeadForge reports logistic-regression AUC ~0.88 on this tier (uses all features).")
    print("Caveats: product-company label; invented deal history (see the module docstring).")


if __name__ == "__main__":
    main()
