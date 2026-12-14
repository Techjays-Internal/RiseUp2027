"""Outbound notification: posts a finished summary to a webhook."""

import os

import httpx


def post_summary(summary: str, url: str | None = None) -> int:
    target = url or os.environ.get("SUMMARY_WEBHOOK_URL", "http://hooks.internal/summaries")
    resp = httpx.post(target, json={"summary": summary}, timeout=10)
    return resp.status_code
