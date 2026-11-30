"""Build data/srbh.duckdb from the SR-BH 2020 CSV.

Two tables, kept apart on purpose:
  requests  what the agent's tools may read: no labels, no cookie, no status message
            (status message is a near-perfect attack giveaway), no real IPs (all rows
            share the router address, so src_ip is meaningless).
  answers   labels per request_id. Only the eval case builder reads this.
"""
from __future__ import annotations

import pathlib
import sys

import duckdb

HERE = pathlib.Path(__file__).parent
CSV = HERE / "raw" / "srbh" / "data_capec_multilabel.csv"
DB = HERE / "srbh.duckdb"

LABEL_COLS = {
    "000 - Normal": "normal",
    "272 - Protocol Manipulation": "capec_272",
    "242 - Code Injection": "capec_242",
    "88 - OS Command Injection": "capec_88",
    "126 - Path Traversal": "capec_126",
    "66 - SQL Injection": "capec_66",
    "16 - Dictionary-based Password Attack": "capec_16",
    "310 - Scanning for Vulnerable Software": "capec_310",
    "153 - Input Data Manipulation": "capec_153",
    "248 - Command Injection": "capec_248",
    "274 - HTTP Verb Tampering": "capec_274",
    "194 - Fake the Source of Data": "capec_194",
    "34 - HTTP Response Splitting": "capec_34",
    "33 - HTTP Request Smuggling": "capec_33",
}


def build(csv: pathlib.Path = CSV, db: pathlib.Path = DB) -> None:
    if not csv.exists():
        sys.exit(f"missing {csv}; run data/download.py first")
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    con.execute("SET TimeZone='UTC'")
    # Read everything as text first: robust against odd quoting/escapes in payloads.
    con.execute(
        f"""
        CREATE TEMP TABLE raw AS
        SELECT row_number() OVER () AS rn, *
        FROM read_csv('{csv}', header=true, all_varchar=true, sample_size=-1,
                      ignore_errors=false, strict_mode=false, parallel=false)
        """
    )
    con.execute(
        """
        CREATE TABLE requests AS
        SELECT
          printf('r%07d', rn)                                        AS request_id,
          strptime(timestamp, '%d/%b/%Y:%H:%M:%S %z')                AS ts,
          request_http_method                                        AS method,
          request_http_request                                       AS path,
          request_http_protocol                                      AS protocol,
          request_user_agent                                         AS user_agent,
          request_referer                                            AS referer,
          request_host                                               AS host,
          request_content_type                                       AS content_type,
          request_body                                               AS body,
          TRY_CAST(response_http_status_code AS INTEGER)             AS status,
          TRY_CAST(response_content_length AS BIGINT)                AS bytes
        FROM raw
        WHERE timestamp IS NOT NULL  -- 2 all-null junk rows in the source CSV
        """
    )
    sel = ", ".join(f'(TRY_CAST("{c}" AS INTEGER) = 1) AS {n}' for c, n in LABEL_COLS.items())
    con.execute(f"CREATE TABLE answers AS SELECT printf('r%07d', rn) AS request_id, {sel} FROM raw WHERE timestamp IS NOT NULL")
    con.execute("CREATE INDEX idx_req_ts ON requests(ts)")
    n, t0, t1 = con.execute("SELECT count(*), min(ts), max(ts) FROM requests").fetchone()
    na = con.execute("SELECT count(*) FILTER (WHERE normal) FROM answers").fetchone()[0]
    print(f"requests={n} normal={na} attack={n - na} span={t0} .. {t1}")
    con.close()


if __name__ == "__main__":
    build()
