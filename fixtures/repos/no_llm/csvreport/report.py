"""Summarise rows and upload the report."""

import csv
import os
from collections import defaultdict

import requests

from csvreport.models import ModelConfig, Row


def load_rows(path: str) -> list[Row]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [Row(r["region"], float(r["amount"])) for r in csv.DictReader(fh)]


def summarise(rows: list[Row]) -> dict[str, float]:
    totals: dict[str, float] = defaultdict(float)
    for row in rows:
        totals[row.region] += row.amount
    return dict(totals)


def generate_report(totals: dict[str, float], config: ModelConfig | None = None) -> str:
    config = config or ModelConfig()
    return "\n".join(f"{k}: {v:.2f} {config.currency}" for k, v in sorted(totals.items()))


def save_report(text: str, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def upload_report(text: str) -> int:
    url = os.environ.get("REPORT_API", "https://reports.example.com/api/upload")
    return requests.post(url, data={"report": text, "format": "txt"}, timeout=30).status_code
