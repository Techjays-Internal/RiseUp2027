"""Prompt alerting: post to the on-call webhook as soon as a target is down."""

import json
import os
from pathlib import Path

import requests


def send_alert(down: list[str]) -> int:
    url = os.environ.get("UPTIME_ALERT_URL", "https://alerts.example.com/hooks/uptime")
    return requests.post(url, json={"down": down}, timeout=10).status_code


def save_status(results: list[dict], path: str = "status.json") -> None:
    Path(path).write_text(json.dumps(results, indent=2), encoding="utf-8")
