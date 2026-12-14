"""Module demo (``make demo-M03``): ingest every fixture into a fresh DuckDB and summarise.

Runs the same code path as the HTTP routes (FastAPI TestClient, in process): OTLP fixtures
to ``POST /ingest/otlp``, the Claude Code hook fixture to ``POST /ingest/hook``.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

import structlog
from fastapi import FastAPI
from fastapi.testclient import TestClient

from telltale_core.config import load_config
from telltale_server.ingest.router import create_ingest_router
from telltale_server.ingest.service import IngestService
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.queue import AsyncioSpanQueue


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", default="fixtures/otlp")
    parser.add_argument("--db", default="data/demo-M03.duckdb")
    args = parser.parse_args(argv)

    db = Path(args.db)
    for suffix in ("", ".wal"):
        Path(str(db) + suffix).unlink(missing_ok=True)
    settings = load_config(overrides={"storage": {"url": str(db)}})
    files = sorted(Path(args.fixtures).glob("*.json"))

    with DuckDBStorage(settings.storage.url) as storage:
        service = IngestService(storage, AsyncioSpanQueue.from_settings(settings), settings)
        unfitted: list[str] = []
        service.subscribe(lambda ev: unfitted.append(ev.kind))
        app = FastAPI()
        app.include_router(create_ingest_router(service))
        with TestClient(app) as client:
            for path in files:
                data = json.loads(path.read_text(encoding="utf-8"))
                route = "/ingest/hook" if isinstance(data, list) else "/ingest/otlp"
                resp = client.post(route, json=data)
                if resp.status_code not in (200, 202):
                    print(f"FAILED {path.name}: {resp.status_code} {resp.text}")
                    return 1
            # Re-deliver everything once: ingest is idempotent.
            dupes = 0
            for path in files:
                data = json.loads(path.read_text(encoding="utf-8"))
                route = "/ingest/hook" if isinstance(data, list) else "/ingest/otlp"
                dupes += client.post(route, json=data).json()["duplicates"]

        c = storage.counts()
        unknown_refs = storage.query(
            "SELECT count(DISTINCT endpoint_id) AS n FROM spans WHERE unknown_endpoint"
        )[0]["n"]
        events = storage.list_unfitted_events(status=None)
        kinds = {k: sum(1 for e in events if e["kind"] == k) for k in ("frame", "bypass")}
        matches = storage.proxy_matches()
        matched = sum(1 for m in matches if m["sdk_span_id"])
        sessions = sorted(storage.list_sessions(), key=lambda s: (-s.calls, s.session_id))

        print(f"ingested {len(files)} fixtures → {db}")
        print(
            f"sessions {c['sessions']} | spans {c['spans']} | payloads {c['payloads']} | "
            f"endpoints {c['endpoints']} known + {unknown_refs} unknown IDs | "
            f"unfitted events {len(events)} (frame {kinds['frame']}, bypass {kinds['bypass']})"
        )
        cov = matched / len(matches) if matches else 0.0
        print(f"proxy↔sdk matched {matched}/{len(matches)} → coverage {cov:.2f}")
        for repo, row in storage.coverage().items():
            print(f"  coverage[{repo}] = {row['coverage']:.2f}")
        top = next(s for s in sessions if s.input_tokens) if sessions else None
        if top:
            cost = f"${top.cost_usd:.4f}" if top.cost_usd is not None else "cost n/a"
            print(
                f"top session {top.session_id}: {top.calls} calls, in={top.input_tokens:,} "
                f"out={top.output_tokens:,} tokens, {cost}"
            )
        print(
            f"re-delivery: {dupes} duplicate spans ignored | queued for sensors "
            f"{service.queue.size()} | events to M08: {len(unfitted)}"
        )
    return 0


if __name__ == "__main__":
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.ERROR))
    sys.exit(main())
