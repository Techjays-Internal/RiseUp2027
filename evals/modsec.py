"""Parse the ModSecurity 30-day audit logs (Lucz and Forstner, 2025, CC BY 4.0) into one table.

    python -m evals.modsec        # data/raw/modsec/extracted/*/modsec_audit.anon.log -> data/raw/modsec/transactions.parquet

The logs are ModSecurity v2 "serial" audit format: one transaction is a run of sections `--<id>-A--` (header),
B (request line and headers), C (request body), F (response headers), H (rule messages) ... Z (end). Only blocked
requests are in the dataset, so there is no benign class here; benign background comes from SR-BH when windows are built.
Malformed transactions are skipped, never fatal.
"""
from __future__ import annotations

import pathlib
import re
from datetime import datetime, timezone
from typing import Iterator

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "modsec"
SECTION = re.compile(r"^--([0-9a-f]+)-([A-Z])--$")
A_LINE = re.compile(r"^\[(\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2} [+-]\d{4})\] (\S+) (\S+) \d+ \S+ \d+$")
REQ_LINE = re.compile(r"^(\S+) (.+) (HTTP/\d(?:\.\d)?)$")
RULE_ID = re.compile(r'\[id "(\d+)"\]')
TAG = re.compile(r'\[tag "([^"]+)"\]')


def _headers(lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for ln in lines:
        if ":" in ln:
            k, v = ln.split(":", 1)
            out.setdefault(k.strip().lower(), v.strip())
    return out


def _transaction(sections: dict[str, list[str]]) -> dict | None:
    try:
        m = A_LINE.match(sections["A"][0])
        if not m:
            return None
        ts = datetime.strptime(m.group(1), "%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
        b = sections["B"]
        rl = REQ_LINE.match(b[0])
        if not rl:
            return None
        h = _headers(b[1:])
        f = sections.get("F") or []
        status = int(f[0].split()[1]) if f and len(f[0].split()) > 1 and f[0].split()[1].isdigit() else None
        fh = _headers(f[1:])
        length = fh.get("content-length")
        body = "\n".join(sections["C"]).strip("\n") if "C" in sections else None
        msgs = [ln for ln in sections.get("H", []) if ln.startswith("Message:")]
        return {"request_id": m.group(2), "ts": ts, "src_ip": m.group(3), "method": rl.group(1), "path": rl.group(2),
                "protocol": rl.group(3), "user_agent": h.get("user-agent"), "referer": h.get("referer"), "host": h.get("host"),
                "status": status, "bytes": int(length) if length and length.isdigit() else None, "body": body or None,
                "rule_ids": sorted({r for ln in msgs for r in RULE_ID.findall(ln)}),
                "tags": sorted({t for ln in msgs for t in TAG.findall(ln)})}
    except (KeyError, IndexError, ValueError):
        return None


def parse_audit(text: str) -> Iterator[dict]:
    """Yield one dict per well-formed transaction, columns named as in the agent's `requests` table plus rule_ids, tags."""
    cur: dict[str, list[str]] = {}
    sec = None
    for line in text.splitlines():
        m = SECTION.match(line)
        if m:
            sec_new = m.group(2)
            if sec_new == "Z":
                tx = _transaction(cur) if cur else None
                if tx:
                    yield tx
                cur, sec = {}, None
                continue
            if sec_new == "A":
                cur = {}                       # a new transaction starts; an unfinished one is dropped
            sec = sec_new
            cur.setdefault(sec, [])
        elif sec is not None:
            cur[sec].append(line)


# CRS tag -> a class the agent can be graded on. `file_probe` (sensitive-file requests such as /.env) can be reported as
# path traversal / file inclusion or as scanning; `command_injection` and `php_injection` are not classes Sherlog's
# taxonomy knows, so windows built from them would be unfair to grade and are not used.
def attack_class(tags: list[str], rule_ids: list[str] | None = None) -> str:
    t = " ".join(tags).lower()
    if "attack-sqli" in t or "sql_injection" in t:
        return "sqli"
    if "attack-xss" in t or "/xss" in t:
        return "xss"
    if "attack-lfi" in t or "attack-rfi" in t or "file_injection" in t or "dir_traversal" in t:
        return "file_probe"
    if "attack-rce" in t or "command_injection" in t:
        return "command_injection"
    if "php_injection" in t or "attack-injection-php" in t:
        return "php_injection"
    if not tags and "444444" in (rule_ids or []):
        return "bad_bot"
    return "other"


def build_table(src: pathlib.Path = RAW / "extracted", out: pathlib.Path = RAW / "transactions.parquet") -> int:
    import pandas as pd
    rows = []
    for f in sorted(src.glob("*/modsec_audit.anon.log")):
        rows.extend(parse_audit(f.read_text(errors="replace")))
    df = pd.DataFrame(rows)
    df["attack_class"] = [attack_class(t, r) for t, r in zip(df["tags"], df["rule_ids"], strict=True)]
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    df["tags"] = df["tags"].map(",".join)
    df["rule_ids"] = df["rule_ids"].map(",".join)
    for c in ("status", "bytes"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")
    import duckdb
    con = duckdb.connect()
    con.register("t", df)
    con.execute(f"COPY (SELECT * FROM t ORDER BY ts) TO '{out}' (FORMAT PARQUET)")
    con.close()
    return len(df)


if __name__ == "__main__":
    print(f"{build_table()} transactions")
