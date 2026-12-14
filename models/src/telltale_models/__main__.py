"""``python -m telltale_models serve|decide`` — run the decision service or ask one question."""

from __future__ import annotations

import argparse
import json
import sys
from urllib.parse import urlparse

from telltale_core.config import load_config, overrides_from_pairs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_models")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("serve", "decide"):
        p = sub.add_parser(name)
        p.add_argument("--config", default=None)
        p.add_argument("--set", action="append", default=[], metavar="section.key=value")
    serve = sub.choices["serve"]
    serve.add_argument("--host", default=None, help="default: host of models.decision.url")
    serve.add_argument(
        "--port", type=int, default=None, help="default: port of models.decision.url"
    )
    dec = sub.choices["decide"]
    dec.add_argument("question")
    dec.add_argument("context")
    args = ap.parse_args(argv)
    settings = load_config(args.config, overrides_from_pairs(args.set))
    if args.cmd == "serve":
        import uvicorn

        from telltale_models.service import create_app

        url = urlparse(settings.models.decision.url)
        uvicorn.run(
            create_app(settings),
            host=args.host or url.hostname or "127.0.0.1",
            port=args.port or url.port or 8090,
            log_level="info",
        )
        return 0
    from telltale_models.engine import DecisionEngine

    d = DecisionEngine(settings.models.decision).decide(args.question, args.context)
    print(json.dumps(d.to_json()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
