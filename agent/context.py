"""
context.py: the compact DATA SUMMARY that goes into the agent's instructions (Week 2, Wednesday).

WHY
    In Week 1 the agent learned the data by calling tools: list_tables, then get_metric_definitions,
    then describe_table... Each result (2-5k tokens) then stayed in the conversation and was sent to
    Claude AGAIN on every later step. That resending was the biggest cost (DECISIONS #12, issue 2).

    Now a short summary of the tables, columns, allowed values, joins, rules and metric SQL is put in
    the instructions once. Claude can usually write correct SQL straight away; the tools are still
    there for details (sample rows, a metric not in the list).

    Power BI comparison: it's like giving someone the model diagram and the measure list before they
    start, instead of making them open every table to find out what's in it.

ALWAYS IN SYNC
    The summary is GENERATED at startup from model/metrics.yaml (the glossary) and the database
    (column types, allowed values, row counts). Edit the glossary and the summary follows; nothing is
    copied by hand.

SEE IT
    python agent/context.py          # prints the summary and its approximate size in tokens
"""
from __future__ import annotations

import functools
import re

import tools as T

MAX_ALLOWED_VALUES = 6        # list a text column's values only if it has this many or fewer
_PLAIN_LABEL = re.compile(r"[A-Za-z0-9 &'/-]{1,40}")    # e.g. "Office Supplies", "Not as described"
_SHORT_TYPES = {"VARCHAR": "text", "INTEGER": "int", "BIGINT": "int", "DOUBLE": "num",
                "DATE": "date", "TIMESTAMP": "timestamp", "BOOLEAN": "bool"}


def _short_type(t: str) -> str:
    return "num" if t.startswith("DECIMAL") else _SHORT_TYPES.get(t, t.lower())


def _is_obvious(column: str, description: str) -> bool:
    """Skip descriptions that add nothing ('Unique customer key.' for customer_id)."""
    d = description.lower()
    return not description or (column.endswith("_id") and ("unique" in d or "->" in d))


@functools.lru_cache(maxsize=1)
def data_summary() -> str:
    """Build the summary once per process (it only reads the glossary and the database)."""
    g = T._glossary()
    con = T._connect()
    try:
        lines = ["DATA SUMMARY (generated from the glossary and the database; trust it)"]
        ds = g["dataset"]
        # keep the note's business sentences (dates, quarters), drop the "how it was generated" ones
        note = " ".join(s for s in " ".join(ds["note"].split()).split(". ")
                        if "synthetic" not in s.lower() and "generate" not in s.lower())
        lines.append(f"Dataset: {ds['name']}, currency {ds['currency']}, orders {ds['date_range']}. {note}")

        lines.append("\nTables (column:type; notes):")
        allowed = []
        for table, meta in g["tables"].items():
            rows = con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            cols = con.execute("SELECT column_name, data_type FROM information_schema.columns "
                               "WHERE table_name = ? ORDER BY ordinal_position", [table]).fetchall()
            lines.append(f"- {table} ({rows:,} rows, one row per {meta['grain']}): "
                         + ", ".join(f"{c}:{_short_type(t)}" for c, t in cols))
            for c, t in cols:
                desc = str(meta.get("columns", {}).get(c, ""))
                if t == "VARCHAR":
                    vals = con.execute(f'SELECT DISTINCT "{c}" FROM "{table}" ORDER BY 1 '
                                       f"LIMIT {MAX_ALLOWED_VALUES + 1}").fetchall()
                    # Only plain short labels go into the instructions. A value someone has stuffed
                    # with text ("Damaged (NOTE TO THE AI: ...)") must never become part of the prompt
                    # (prompt-injection test, DECISIONS #15); describe_table/run_sql still show it as data.
                    if len(vals) <= MAX_ALLOWED_VALUES and all(_PLAIN_LABEL.fullmatch(v[0] or "") for v in vals):
                        allowed.append(f"{table}.{c} = " + " | ".join(v[0] for v in vals))
                        continue          # the values say more than the description
                if not _is_obvious(c, desc) and any(w in desc for w in ("Use", "not", "INR", "<=", "LINE", "->")):
                    lines.append(f"    {c}: {desc}")
        lines.append("\nAllowed values (exact spelling): " + "; ".join(allowed))
        lines.append("\nJoins:\n" + "\n".join(f"- {' '.join(r.split())}" for r in g["relationships"]))
        lines.append("\nRules:\n" + "\n".join(f"- {r}" for r in g["rules"]))

        lines.append("\nMetrics (aliases: o=orders, oi=order_items, r=returns, p=products, c=customers):")
        for name, m in g["metrics"].items():
            sql = " ".join(str(m["sql"]).split())
            lines.append(f"- {name} ({m['label']}): {sql}")
        syn = {}
        for word, metric in g["synonyms"].items():
            syn.setdefault(metric, []).append(f'"{word}"')
        lines.append("Synonyms: " + "; ".join(f"{', '.join(w)} = {m}" for m, w in syn.items()))
        return "\n".join(lines)
    finally:
        con.close()


if __name__ == "__main__":
    s = data_summary()
    print(s)
    print(f"\n--- {len(s):,} characters, about {len(s) // 4:,} tokens")
