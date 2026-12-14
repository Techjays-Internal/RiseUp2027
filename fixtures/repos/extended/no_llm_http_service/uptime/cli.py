"""uptime-check <url-or-host> ..."""

import sys

from uptime.alerts import save_status, send_alert
from uptime.checks import check_url, ping_host


def main(argv: list[str] | None = None) -> int:
    targets = sys.argv[1:] if argv is None else argv
    results = [check_url(t) if t.startswith("http") else ping_host(t) for t in targets]
    save_status(results)
    down = [r["target"] for r in results if not r["up"]]
    if down:
        send_alert(down)
    return 1 if down else 0


if __name__ == "__main__":
    raise SystemExit(main())
