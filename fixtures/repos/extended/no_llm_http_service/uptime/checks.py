"""HTTP and ping checks."""

import subprocess
import time

import requests


def check_url(url: str, timeout: float = 5.0) -> dict:
    """Status and completion time (ms) of one HTTP GET."""
    start = time.monotonic()
    try:
        status = requests.get(url, timeout=timeout).status_code
    except requests.RequestException:
        status = 0
    return {"target": url, "up": 200 <= status < 400, "completion_ms": int((time.monotonic() - start) * 1000)}


def ping_host(host: str) -> dict:
    proc = subprocess.run(["ping", "-c", "1", host], capture_output=True, text=True, timeout=10)
    return {"target": host, "up": proc.returncode == 0}
