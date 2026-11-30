"""The agent's tools. Every number in an answer must come from one of these."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path

WAGE_SHARE_OF_COMP = 0.70     # BLS ECEC June 2026, private industry: wages are 70.0% of total compensation
PAID_HOURS_PER_YEAR = 2080
MAX_DOC_CHARS = 6000


class ToolError(Exception):
    """An error the model can act on. The message is sent back to it as the tool result."""


class Toolbox:
    def __init__(self, company_dir: str | Path):
        self.root = Path(company_dir)
        self.docs = self.root / "docs"
        if not self.docs.is_dir():
            raise FileNotFoundError(f"No docs folder in {self.root}")
        with open(self.root / "roles.csv", newline="") as f:
            self.roles = {r["role"].lower(): r for r in csv.DictReader(f)}

    def list_documents(self) -> dict:
        out = []
        for p in sorted(self.docs.glob("*.md")):
            if not p.is_file() or p.resolve().parent != self.docs.resolve():   # same rule as read_document
                continue
            first = next(iter(p.read_text().splitlines()), "").lstrip("# ").strip()
            out.append({"name": p.name, "title": first})
        return {"documents": out}

    def read_document(self, name: str) -> dict:
        if not isinstance(name, str) or not name or any(c in name for c in ("/", "\\", "..", "\x00")):
            raise ToolError("Give a file name from list_documents, not a path.")
        p = (self.docs / name).resolve()
        if p.parent != self.docs.resolve() or p.suffix != ".md" or not p.is_file():
            raise ToolError(f"No document named {name!r}. Call list_documents to see the names.")
        text = p.read_text()
        return {"name": name, "text": text[:MAX_DOC_CHARS], "truncated": len(text) > MAX_DOC_CHARS}

    def get_counts(self) -> dict:
        with open(self.root / "monthly_counts.csv", newline="") as f:
            rows = list(csv.DictReader(f))
        return {"source": "monthly_counts.csv", "rows": rows,
                "note": "A metric that is not listed here is not tracked. Do not estimate it; ask the client."}

    def calculate_cost(self, cases_per_month: float, steps: list[dict]) -> dict:
        """steps: [{"role": "CS Rep", "minutes": 6}, ...] for one case."""
        try:
            cases = float(cases_per_month)
        except (TypeError, ValueError):
            raise ToolError("cases_per_month must be a number taken from get_counts.")
        if not math.isfinite(cases) or cases <= 0:
            raise ToolError("cases_per_month must be a number greater than zero.")
        if isinstance(steps, str):          # models sometimes send the list as a JSON string
            try:
                steps = json.loads(steps)
            except ValueError:
                pass
        if not isinstance(steps, list) or not steps or not all(isinstance(s, dict) for s in steps):
            raise ToolError('steps must be a list like [{"role": "CS Rep", "minutes": 6}].')
        hours = low = high = 0.0
        by_role = []
        for s in steps:
            role = str(s.get("role", "")).strip()
            row = self.roles.get(role.lower())
            if row is None:
                raise ToolError(f"Unknown role {role!r}. Known roles: {', '.join(r['role'] for r in self.roles.values())}.")
            try:
                minutes = float(s.get("minutes"))
            except (TypeError, ValueError):
                raise ToolError(f"minutes for {role} must be a number taken from a document.")
            if not math.isfinite(minutes) or minutes <= 0:
                raise ToolError(f"minutes for {role} must be a number greater than zero.")
            h = cases * 12 * minutes / 60
            lo = h * int(row["salary_low_usd"]) / WAGE_SHARE_OF_COMP / PAID_HOURS_PER_YEAR
            hi = h * int(row["salary_high_usd"]) / WAGE_SHARE_OF_COMP / PAID_HOURS_PER_YEAR
            hours, low, high = hours + h, low + lo, high + hi
            by_role.append({"role": row["role"], "annual_hours": round(h), "annual_cost_usd": round((lo + hi) / 2)})
        return {"annual_hours": round(hours), "annual_cost_usd": round((low + high) / 2),
                "annual_cost_low_usd": round(low), "annual_cost_high_usd": round(high), "by_role": by_role,
                "method": "hours x fully loaded hourly cost; loaded cost = salary / 0.70 / 2080, salary range from roles.csv"}

    def total_cost(self, annual_costs_usd: list) -> dict:
        """Add up yearly costs that calculate_cost already returned, for totals and comparisons."""
        if isinstance(annual_costs_usd, str):
            try:
                annual_costs_usd = json.loads(annual_costs_usd)
            except ValueError:
                raise ToolError("annual_costs_usd must be a list of numbers, like [298929, 150857].")
        if not isinstance(annual_costs_usd, list) or not annual_costs_usd:
            raise ToolError("annual_costs_usd must be a non-empty list of numbers from calculate_cost results.")
        vals = []
        for v in annual_costs_usd:
            try:
                f = float(v)
            except (TypeError, ValueError):
                raise ToolError(f"{v!r} is not a number. Pass the annual_cost_usd figures from calculate_cost.")
            if not math.isfinite(f) or f < 0:
                raise ToolError(f"{v!r} is not a valid cost.")
            vals.append(f)
        ordered = sorted(vals, reverse=True)
        return {"total_usd": round(sum(vals)), "count": len(vals),
                "gaps_between_ranked_usd": [round(a - b) for a, b in zip(ordered, ordered[1:])],
                "note": "Totals and gaps of the figures given; quote these, never compute them yourself."}


TOOL_SPECS = [
    {"name": "list_documents", "description": "List the company's documents with their titles.", "args": {}},
    {"name": "read_document", "description": "Read one document by file name.", "args": {"name": "file name from list_documents"}},
    {"name": "get_counts", "description": "Monthly volumes from the company's own system reports.", "args": {}},
    {"name": "calculate_cost", "description": "Yearly hours and cost of one task. Use it for every cost figure; never work a cost out yourself.",
     "args": {"cases_per_month": "number from get_counts", "steps": 'list of {"role": str, "minutes": number} for one case, from the documents'}},
    {"name": "total_cost", "description": "Total of several yearly costs, and the gaps between them when ranked. Use it for any total or difference.",
     "args": {"annual_costs_usd": "list of annual_cost_usd figures from calculate_cost"}},
]
