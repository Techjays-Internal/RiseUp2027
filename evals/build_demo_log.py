"""Build demo/sample_logs.parquet: ~3 days of web logs with four attack campaigns at known times.

Same method and caveats as the golden set (see DECISIONS.md): benign and attack rows are real SR-BH
requests, IPs and timestamps are synthetic. The file is for the UI demo, not for scoring.
Run: python -m evals.build_demo_log   (needs data/srbh.duckdb; the output is committed so demos work from a clone)
"""
from __future__ import annotations

import json
import pathlib
import random
from datetime import datetime, timedelta, timezone

import duckdb
import pandas as pd

from evals.build_cases import (COLS, DB, SCARY_PATHS, CampaignSpec, assign, gen_ips, pick_attack, pick_benign)

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"
START = datetime(2020, 7, 16, 0, 0, tzinfo=timezone.utc)
DAYS = 3
N_BENIGN = 18000
SEED = 2020

# (campaign, when it starts, in hours after START)
CAMPAIGNS = [
    (CampaignSpec("sqli", 120, 1, duration_min=25), 14 + 20 / 60, "SQL injection, day 1 afternoon"),
    (CampaignSpec("scanning", 150, 1, duration_min=3), 24 + 22, "Scanner burst, day 2 late evening"),
    (CampaignSpec("xss", 40, 1, duration_min=12), 48 + 19 + 15 / 60, "XSS, day 3 evening (inside the last 6 hours)"),
    (CampaignSpec("path_traversal", 50, 1, duration_min=10), 48 + 21 + 40 / 60,
     "Path traversal, day 3 night (inside the last 6 hours)"),
]


def diurnal_times(rng: random.Random, n: int) -> list[datetime]:
    """Busier in the day than at night, so the traffic chart looks like a real site."""
    hours = [(h, 0.35 + 0.65 * max(0.0, 1 - abs((h % 24) - 14) / 12)) for h in range(DAYS * 24)]
    picked = rng.choices([h for h, _ in hours], weights=[w for _, w in hours], k=n)
    return sorted(START + timedelta(hours=h, seconds=rng.uniform(0, 3599)) for h in picked)


def main() -> None:
    con = duckdb.connect(str(DB), read_only=True)
    con.execute("SET TimeZone='UTC'")
    rng = random.Random(SEED)
    used: set[str] = set()
    parts, campaigns = [], []

    b = pick_benign(con, N_BENIGN, SEED)
    ips = gen_ips(rng, 300, used)
    b = b.copy()
    b["src_ip"] = rng.choices(ips, weights=[1 / (i + 1) ** 0.8 for i in range(len(ips))], k=len(b))
    b["ts"] = diurnal_times(rng, len(b))
    parts.append(b)

    for i, (spec, at_h, label) in enumerate(CAMPAIGNS):
        df = pick_attack(con, spec.kind, spec.n, SEED * 100 + i, offset=SEED + i)
        aips = gen_ips(rng, spec.n_ips, used)
        t0 = START + timedelta(hours=at_h)
        df = assign(df, aips, rng, t0, timedelta(minutes=spec.duration_min))
        parts.append(df)
        campaigns.append({"label": label, "kind": spec.kind, "attacker_ips": sorted(aips),
                          "first_seen": df["ts"].min().isoformat(), "last_seen": df["ts"].max().isoformat(),
                          "n_requests": len(df)})

    sips = gen_ips(rng, len(SCARY_PATHS), used)
    rows = [{"request_id": f"s{i + 1:07d}", "method": "GET", "path": p, "protocol": "HTTP/1.1",
             "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/84.0 Safari/537.36",
             "referer": "http://test-site.com/blog/", "host": "test-site.com", "status": 200,
             "bytes": 18000 + i * 311, "body": None} for i, p in enumerate(SCARY_PATHS)]
    parts.append(assign(pd.DataFrame(rows), sips, rng, START + timedelta(hours=48 + 17), timedelta(hours=5)))

    win = pd.concat(parts, ignore_index=True).sort_values("ts").reset_index(drop=True).reindex(columns=COLS)
    for col in ("status", "bytes"):
        win[col] = pd.to_numeric(win[col], errors="coerce").astype("Int64")
    win["ts"] = pd.to_datetime(win["ts"], utc=True)
    OUT.mkdir(exist_ok=True)
    tmp = duckdb.connect()
    tmp.register("win", win)
    tmp.execute(f"COPY (SELECT * FROM win ORDER BY ts) TO '{OUT / 'sample_logs.parquet'}' "
                "(FORMAT PARQUET, COMPRESSION ZSTD)")
    key = {"description": "Demo log: 3 days, synthetic IPs/timestamps, real SR-BH requests",
           "start": win["ts"].min().isoformat(), "end": win["ts"].max().isoformat(), "n_requests": int(len(win)),
           "campaigns": campaigns,
           "benign_but_scary": "6 blog searches containing 'union select' etc. on day 3 evening; not attacks"}
    (OUT / "answer.json").write_text(json.dumps(key, indent=2))
    print(json.dumps(key, indent=2))


if __name__ == "__main__":
    main()
