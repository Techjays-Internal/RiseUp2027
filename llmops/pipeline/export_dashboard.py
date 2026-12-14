"""Export every panel of a live CloudWatch dashboard, unchanged, as evidence (read-only AWS calls).

Metric panels are rendered by CloudWatch itself (GetMetricWidgetImage) from the dashboard's own widget
definition, so nothing is re-drawn or edited locally. Text panels cannot be rendered as images; their
markdown is saved verbatim. The dashboard definition is saved too, so every image can be traced to it.

  python export_dashboard.py --dashboard llm-gateway-demo --out ../results/dashboard-live-20261211 --hours 2
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import UTC, datetime
from pathlib import Path


def widget_requests(body: dict, start: str, end: str) -> list[tuple[int, str, dict]]:
    """(position, kind, payload) per widget: a GetMetricWidgetImage request for metric widgets, the markdown for text."""
    out = []
    for i, w in enumerate(body.get("widgets", []), 1):
        props = dict(w.get("properties") or {})
        if w.get("type") == "text":
            out.append((i, "text", {"markdown": props.get("markdown", "")}))
        elif w.get("type") == "metric":
            props.update({"start": start, "end": end, "width": 900, "height": 400})
            out.append((i, "metric", props))
        else:  # e.g. alarm-status widgets: CloudWatch cannot render them as images
            out.append((i, "skipped", {"type": w.get("type", "?"), "title": props.get("title", "")}))
    return out


def slug(title: str) -> str:
    s = "".join(c.lower() if c.isalnum() else "-" for c in title).strip("-")
    while "--" in s:
        s = s.replace("--", "-")
    return s[:60] or "panel"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dashboard", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--hours", type=float, default=2, help="time window ending now")
    ap.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    a = ap.parse_args()

    import boto3
    cw = boto3.client("cloudwatch", region_name=a.region)
    body = json.loads(cw.get_dashboard(DashboardName=a.dashboard)["DashboardBody"])
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "dashboard-definition.json").write_text(json.dumps(body, indent=2))
    exported_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = []
    for i, kind, payload in widget_requests(body, f"-PT{int(a.hours * 60)}M", "P0D"):
        if kind == "skipped":
            rows.append(f"| {i:02d} | {payload['title']} ({payload['type']} widget: not renderable as an image) | see dashboard-definition.json |")
            continue
        if kind == "text":
            name = f"{i:02d}-text.md"
            (a.out / name).write_text(payload["markdown"])
            rows.append(f"| {i:02d} | text (markdown saved verbatim) | [{name}]({name}) |")
            continue
        img = cw.get_metric_widget_image(MetricWidget=json.dumps(payload), OutputFormat="png")["MetricWidgetImage"]
        name = f"{i:02d}-{slug(payload.get('title', ''))}.png"
        (a.out / name).write_bytes(img)
        rows.append(f"| {i:02d} | {payload.get('title', '')} | [{name}]({name}) |")
    (a.out / "README.md").write_text("\n".join([
        f"# Dashboard `{a.dashboard}`: live export", "",
        f"Exported {exported_at} (UTC) with `llmops/pipeline/export_dashboard.py`: every metric panel rendered by CloudWatch "
        f"(GetMetricWidgetImage) from the live dashboard definition ([dashboard-definition.json](dashboard-definition.json)), "
        f"last {a.hours:g} h, nothing re-drawn locally. Text panels are saved as markdown.", "",
        "| Panel | Title | File |", "|---|---|---|", *rows, ""]))
    print(f"exported {len(rows)} panels to {a.out}")


if __name__ == "__main__":
    main()
