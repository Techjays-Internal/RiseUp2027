"""The agent's request-level precision, recall and F1, from a saved result file, for comparison with the ML baseline.

    python -m baseline.agent_request_level evals/results/<file>.json

The agent reports campaigns (IPs), not requests, so a request counts as flagged when its source IP is in a reported
campaign. The ML baseline is scored the same way against the same `attack_request_ids`.
"""
from __future__ import annotations

import json
import pathlib
import sys

import duckdb

ROOT = pathlib.Path(__file__).resolve().parents[1]


def request_level(key: dict, report: dict | None, df) -> dict:
    ips = {ip for c in (report or {}).get("campaigns", []) for ip in c.get("source_ips", [])}
    flagged = set(df.loc[df["src_ip"].isin(ips), "request_id"])
    truth = set(key.get("attack_request_ids", []))
    return {"tp": len(flagged & truth), "fp": len(flagged - truth), "fn": len(truth - flagged)}


def summarise(path: pathlib.Path) -> dict:
    data = json.loads(path.read_text())
    tot = {"tp": 0, "fp": 0, "fn": 0}
    for r in data["results"]:
        d = ROOT / "evals" / "cases" / data["split"] / r["case"]
        key = json.loads((d / "answer.json").read_text())
        df = duckdb.sql(f"select request_id, src_ip from '{d / 'window.parquet'}'").df()
        for k, v in request_level(key, r.get("report"), df).items():
            tot[k] += v
    p = tot["tp"] / (tot["tp"] + tot["fp"]) if tot["tp"] + tot["fp"] else 0.0
    rc = tot["tp"] / (tot["tp"] + tot["fn"]) if tot["tp"] + tot["fn"] else 0.0
    return {**tot, "precision": round(p, 4), "recall": round(rc, 4), "f1": round(2 * p * rc / (p + rc), 4) if p + rc else 0.0}


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(pathlib.Path(f).name, summarise(pathlib.Path(f)))
