"""Wait until an HTTP URL answers (any status < 500). Usage: wait_for_http.py URL [SECONDS]."""

from __future__ import annotations

import sys
import time
import urllib.error
import urllib.request


def wait(url: str, timeout_s: float) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as resp:  # noqa: S310 (local URL)
                if resp.status < 500:
                    return True
        except urllib.error.HTTPError as exc:
            if exc.code < 500:
                return True
        except (urllib.error.URLError, OSError):
            pass
        time.sleep(0.5)
    return False


if __name__ == "__main__":
    target = sys.argv[1]
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
    if wait(target, seconds):
        print(f"up: {target}")
        sys.exit(0)
    print(f"timed out after {seconds:.0f}s waiting for {target}", file=sys.stderr)
    sys.exit(1)
