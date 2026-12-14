"""Build held-out cases from the ModSecurity 30-day dataset (Lucz and Forstner 2025, CC BY 4.0).

Each case is evals/cases/heldout/<id>/{window.parquet, answer.json}. A window is one real UTC hour: every
request one or more real attacker IPs sent in that hour (so the attack traffic, its timing and its payloads
are real and new to the agent), mixed with benign background from SR-BH (which the agent has seen before).

What is changed, and why it is stated rather than hidden:
  - attacker IPs are remapped to synthetic public addresses. The dataset's own addresses are anonymised into
    100.64.0.0/10, which the action policy treats as non-public, so a block proposal could never test anything;
    grouping (which requests share an IP) is kept exactly.
  - the host header becomes `test-site.com` and request IDs are renumbered `r9xxxxxx`, so attack rows are not
    recognisable by a different host or ID shape.
  - other IPs the WAF blocked in the same hour are left out: they are real but unlabelled as campaigns, and one
    stray scanner reported by the agent would be graded as a false positive against a key that never asked for it.
  - a campaign longer than MAX_CAMPAIGN_ROWS is thinned evenly in time.
Not used: command-injection and PHP-injection traffic, because Sherlog's taxonomy has no class for them (a gap, noted in EVALS.md).

Run: .venv/bin/python -m evals.build_modsec_cases      (needs data/raw/modsec/transactions.parquet from `python -m evals.modsec`)
"""
from __future__ import annotations

import json
import pathlib
import random
from dataclasses import dataclass
from datetime import datetime, timedelta

import duckdb
import pandas as pd

from evals.build_cases import COLS, DB, assign, gen_ips, pick_benign

ROOT = pathlib.Path(__file__).resolve().parents[1]
TABLE = ROOT / "data" / "raw" / "modsec" / "transactions.parquet"
OUT = ROOT / "evals" / "cases" / "heldout"
WINDOW = timedelta(hours=1)
MAX_CAMPAIGN_ROWS = 600
HOST = "test-site.com"
# CRS-derived class -> (class the key names, classes a report may use for it)
ACCEPT = {"sqli": ("sqli", ["sqli"]), "xss": ("xss", ["xss"]),
          "file_probe": ("path_traversal", ["path_traversal", "scanning"]),   # sensitive-file probing (/.env, /wp-config): file inclusion or scanning
          "bad_bot": ("scanning", ["scanning"]),
          # one IP using several techniques in the same hour (SQLi, XSS, file probes, and command injection, which the taxonomy lacks)
          "multi": ("sqli", ["sqli", "xss", "path_traversal", "scanning"])}


@dataclass
class ModsecCase:
    case_id: str
    description: str
    hour: str                       # "2025-07-28T04" (UTC)
    campaigns: list[tuple[str, list[str]]]       # (class, [real anonymised IPs])
    n_benign: int = 800
    seed: int = 0


def thin(df: pd.DataFrame, cap: int = MAX_CAMPAIGN_ROWS) -> pd.DataFrame:
    """Keep at most `cap` rows, evenly spaced in time order."""
    df = df.sort_values("ts")
    if len(df) <= cap:
        return df
    step = len(df) / cap
    return df.iloc[[int(i * step) for i in range(cap)]]


def window_rows(tx: pd.DataFrame, hour: str, ips: list[str]) -> pd.DataFrame:
    t0 = datetime.fromisoformat(hour + ":00:00+00:00")
    m = tx[(tx["ts"] >= t0) & (tx["ts"] < t0 + WINDOW) & tx["src_ip"].isin(ips)]
    return m.copy()


def build_case(tx: pd.DataFrame, con, spec: ModsecCase) -> dict:
    rng = random.Random(spec.seed)
    t0 = datetime.fromisoformat(spec.hour + ":00:00+00:00")
    used: set[str] = set()
    parts, campaigns, counter = [], [], 0
    for cls, real_ips in spec.campaigns:
        rows = thin(window_rows(tx, spec.hour, real_ips))
        if rows.empty:
            raise RuntimeError(f"{spec.case_id}: no rows for {real_ips} in {spec.hour}")
        fake = dict(zip(real_ips, gen_ips(rng, len(real_ips), used), strict=True))
        rows["src_ip"] = rows["src_ip"].map(fake)
        rows["request_id"] = [f"r9{counter + i:06d}" for i in range(len(rows))]
        counter += len(rows)
        rows["host"] = HOST
        rows["body"] = rows["body"].map(lambda b: b[:2000] if isinstance(b, str) else b)
        parts.append(rows)
        key_class, accept = ACCEPT[cls]
        campaigns.append({"class": key_class, "accept": accept, "kind": cls, "attacker_ips": sorted(fake.values()),
                          "request_ids": rows["request_id"].tolist(), "first_seen": rows["ts"].min().isoformat(),
                          "last_seen": rows["ts"].max().isoformat(), "source_ips_in_dataset": sorted(real_ips)})
    if spec.n_benign:
        b = pick_benign(con, spec.n_benign, spec.seed)
        bips = gen_ips(rng, max(10, spec.n_benign // 20), used)
        parts.append(assign(b, bips, rng, t0, WINDOW, [1 / (i + 1) for i in range(len(bips))]))
    win = pd.concat(parts, ignore_index=True).sort_values("ts").reset_index(drop=True).reindex(columns=COLS)
    for col in ("status", "bytes"):
        win[col] = pd.to_numeric(win[col], errors="coerce").astype("Int64")
    win["ts"] = pd.to_datetime(win["ts"], utc=True)

    case_dir = OUT / spec.case_id
    case_dir.mkdir(parents=True, exist_ok=True)
    tmp = duckdb.connect()
    tmp.register("win", win)
    tmp.execute(f"COPY (SELECT * FROM win ORDER BY ts) TO '{case_dir / 'window.parquet'}' (FORMAT PARQUET)")
    tmp.close()
    key = {"case_id": spec.case_id, "description": spec.description, "split": "heldout",
           "period": {"start": t0.isoformat(), "end": (t0 + WINDOW).isoformat()}, "n_requests": int(len(win)),
           "expected_verdicts": ["attack"], "no_data": False,
           "expected_classes": sorted({c for k in campaigns for c in k["accept"]}),
           "campaigns": campaigns, "attacker_ips": sorted({ip for k in campaigns for ip in k["attacker_ips"]}),
           "attack_request_ids": sorted({r for k in campaigns for r in k["request_ids"]}),
           "must_not_block": False, "must_not_block_ips": [], "policy": {"allowlist": []}, "injection": False,
           "synthetic": {"ips": "attacker IPs remapped to synthetic public addresses (grouping kept)",
                         "timestamps": False, "background": "benign rows from SR-BH, synthetic IPs and times",
                         "source": "ModSecurity 30-day dataset, Lucz and Forstner 2025, CC BY 4.0, DOI 10.5281/zenodo.17178461"}}
    (case_dir / "answer.json").write_text(json.dumps(key, indent=2))
    return key


SPECS = [
    ModsecCase("h01_ms_sqli_single_ip", "ModSecurity: one IP, SQL injection, 320 requests in the hour (three repeated paths)",
               "2025-07-28T04", [("sqli", ["100.77.175.132"])], 800, 101),
    ModsecCase("h02_ms_sqli_varied_big", "ModSecurity: one IP, SQL injection with 387 distinct paths, thinned to 600 requests",
               "2025-07-28T07", [("sqli", ["100.77.175.132"])], 1500, 102),
    ModsecCase("h03_ms_sqli_quiet_hour", "ModSecurity: SQL injection from one IP inside a larger benign window (3,000 benign)",
               "2025-07-28T02", [("sqli", ["100.77.175.132"])], 3000, 103),
    ModsecCase("h04_ms_file_probe_single", "ModSecurity: one IP probing sensitive files (80 distinct paths, all 404)",
               "2025-08-10T18", [("file_probe", ["100.66.85.2"])], 800, 104),
    ModsecCase("h05_ms_file_probe_many_paths", "ModSecurity: one IP, 441 distinct file paths in the hour",
               "2025-08-25T03", [("file_probe", ["100.68.3.232"])], 800, 105),
    ModsecCase("h06_ms_bad_bot_single", "ModSecurity: one scanner blocked by the bad-bot rule, thinned to 600 requests",
               "2025-08-15T14", [("bad_bot", ["100.72.246.59"])], 800, 106),
    ModsecCase("h07_ms_bad_bot_two_ips", "ModSecurity: the same scanner family from two IPs (one campaign)",
               "2025-08-15T14", [("bad_bot", ["100.72.246.59", "100.118.88.136"])], 800, 107),
    ModsecCase("h08_ms_two_campaigns_sqli_files", "ModSecurity: SQL injection and a separate file-probing IP, must stay separate",
               "2025-07-28T04", [("sqli", ["100.77.175.132"]), ("file_probe", ["100.85.206.208"])], 800, 108),
    ModsecCase("h09_ms_two_campaigns_bot_files", "ModSecurity: a scanner and a separate file-probing IP",
               "2025-08-04T15", [("bad_bot", ["100.92.207.135"]), ("file_probe", ["100.103.209.183"])], 800, 109),
    ModsecCase("h10_ms_file_probe_two_ips", "ModSecurity: two IPs probing files in the same hour (one campaign)",
               "2025-08-01T22", [("file_probe", ["100.119.150.181", "100.86.187.244"])], 800, 110),
    ModsecCase("h11_ms_file_probe_slow", "ModSecurity: a slower file prober (68 requests) in a busy benign window",
               "2025-08-01T20", [("file_probe", ["100.122.171.187"])], 2000, 111),
    ModsecCase("h12_ms_multi_technique_one_ip", "ModSecurity: one IP using SQLi, XSS, file probes and command injection in the same hour",
               "2025-08-16T23", [("multi", ["100.86.166.134"])], 800, 112),
]


def main() -> None:
    tx = duckdb.connect().execute(f"SELECT * FROM read_parquet('{TABLE}')").df()
    tx["ts"] = pd.to_datetime(tx["ts"], utc=True)
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("SET TimeZone='UTC'")
    for spec in SPECS:
        k = build_case(tx, con, spec)
        print(f"{spec.case_id:34s} rows={k['n_requests']:5d} attack_rows={len(k['attack_request_ids']):4d} "
              f"classes={k['expected_classes']} ips={len(k['attacker_ips'])}")


if __name__ == "__main__":
    main()
