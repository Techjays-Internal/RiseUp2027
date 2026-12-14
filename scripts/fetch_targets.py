"""Fetch the pinned demo target snapshots (M12-T01).

    uv run python scripts/fetch_targets.py              # every target in targets.yaml
    uv run python scripts/fetch_targets.py mini-swe-agent react-agent
    uv run python scripts/fetch_targets.py --force      # re-clone even if already pinned

Clones each git target at its pinned commit into fixtures/targets/<id>/src (gitignored)
(local, in-repo targets are only checked), checks its license, writes
fixtures/targets/<id>/SNAPSHOT.md and fixtures/targets/LICENSES.md.
Exit 1 if any target failed (the others are still fetched).
"""

from __future__ import annotations

import argparse
import sys

from telltale_server.scenarios.fetch import fetch_all
from telltale_server.scenarios.targets import RegistryError, load_registry


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("ids", nargs="*", help="target ids (default: all)")
    ap.add_argument("--registry", help="path to targets.yaml")
    ap.add_argument("--force", action="store_true", help="re-clone even if already at the pin")
    args = ap.parse_args(argv)
    try:
        registry = load_registry(args.registry)
        results = fetch_all(registry, args.ids or None, force=args.force)
    except RegistryError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for r in results:
        if r.ok:
            state = "already pinned" if r.skipped else "fetched"
            print(f"{r.id:<20} {state} {(r.commit or '')[:12]}  {r.verdict}")
        else:
            print(f"{r.id:<20} FAILED  {r.error}", file=sys.stderr)
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
