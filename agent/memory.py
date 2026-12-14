"""Campaign memory: a small JSON file so a later window can say "same campaign as before".

Matching is done here, in code, after the run: same attack class and at least one shared source IP. The model
never writes to memory and cannot claim a recurrence, so text in the logs cannot forge one. Memory is only
a label on the report; no action is taken from it. Eval runs pass no memory.
"""
from __future__ import annotations

import json
import os
import pathlib
import tempfile
import threading
from datetime import datetime

from agent.schemas import InvestigationReport, Recurring
from agent.taxonomy import classify

DEFAULT_PATH = pathlib.Path(__file__).resolve().parents[1] / "state" / "campaigns.json"


class CampaignMemory:
    def __init__(self, path: str | pathlib.Path = DEFAULT_PATH):
        self.path = pathlib.Path(path)
        self._lock = threading.Lock()

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text())
            if isinstance(data, dict) and isinstance(data.get("campaigns"), list):
                return data
        except (OSError, ValueError):
            pass
        return {"campaigns": []}     # missing or corrupt: start empty rather than crash an investigation

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

    def observe(self, report: InvestigationReport) -> list[Recurring]:
        """Record this window's campaigns; return which ones were seen in an earlier window."""
        if not report.campaigns:
            return []
        win = [report.period.start.isoformat(), report.period.end.isoformat()]
        out: list[Recurring] = []
        with self._lock:
            data = self._load()
            for i, c in enumerate(report.campaigns):
                classes, ips = classify(c.technique), set(c.source_ips)
                hit = next((m for m in data["campaigns"]
                            if set(m["classes"]) & classes and ips & set(m["source_ips"])), None)
                if hit is None:
                    hit = {"id": f"c{len(data['campaigns']) + 1:03d}", "classes": sorted(classes), "technique": c.technique,
                           "source_ips": [], "target_paths": [], "first_seen": c.first_seen.isoformat(), "windows": []}
                    data["campaigns"].append(hit)
                else:
                    earlier = [w for w in hit["windows"] if w["window"] != win]
                    if earlier:
                        out.append(Recurring(
                            campaign_index=i, memory_id=hit["id"], first_seen_overall=datetime.fromisoformat(hit["first_seen"]),
                            windows_seen_before=len(earlier), last_window_end=datetime.fromisoformat(max(w["window"][1] for w in earlier))))
                hit["source_ips"] = sorted(set(hit["source_ips"]) | ips)
                hit["target_paths"] = sorted(set(hit["target_paths"]) | set(c.target_paths))[:50]
                hit["first_seen"] = min(hit["first_seen"], c.first_seen.isoformat())
                hit["windows"] = [w for w in hit["windows"] if w["window"] != win] + [
                    {"window": win, "request_count": c.request_count}]   # same window run twice counts once
            self._save(data)
        return out
