"""Enrich rows with data from a REST API."""

import os

import requests

BASE_URL = os.environ.get("ENRICH_API_URL", "https://api.example.test/v1")


def lookup_country(code: str) -> dict:
    resp = requests.get(f"{BASE_URL}/countries/{code}", timeout=10)
    resp.raise_for_status()
    return resp.json()


def enrich_rows(rows: list[dict]) -> list[dict]:
    cache: dict[str, dict] = {}
    out = []
    for row in rows:
        code = row.get("country", "").upper()
        if code not in cache:
            cache[code] = lookup_country(code)
        out.append({**row, "region": cache[code].get("region")})
    return out
