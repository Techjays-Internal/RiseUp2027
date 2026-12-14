"""Deterministic core of the PM ritual: rules only, no network.

This is the BASELINE the LLM layer must beat on the evals. It does three things:
  1. build_graph      - a small context graph (meetings, people, initiatives)
  2. find_open_loops  - action items from recent meetings with no later closing note
  3. rank_calendar / score_initiatives - what to prioritise today and next week
"""
import re
from datetime import date, timedelta

# Tagged action items in notes look like: "[A-101] Send revised tier table to Dana by Wed"
# A closing mention in a LATER meeting looks like: "A-101 done" (or closed / sent / shipped).
# Untagged commitments ("she'd send it by Monday") are deliberately NOT caught here.
# That gap is what the LLM layer is for, and the evals measure it.
ACTION_RE = re.compile(r"\[(A-\d+)\]\s*(.+)")
CLOSE_RE = re.compile(r"\b(A-\d+)\b.*?\b(done|closed|sent|shipped)\b", re.IGNORECASE)


def build_graph(meetings, initiatives):
    """Context graph as {"nodes": {id: attrs}, "edges": [(src, relation, dst)]}."""
    nodes, edges = {}, []
    for ini in initiatives:
        nodes[f"initiative:{ini['id']}"] = {"type": "initiative", "name": ini["name"]}
    for m in meetings:
        mid = f"meeting:{m['id']}"
        nodes[mid] = {"type": "meeting", "title": m["title"], "date": m["date"]}
        if m.get("initiative"):
            edges.append((mid, "relates_to", f"initiative:{m['initiative']}"))
        for person in m.get("attendees", []):
            pid = "person:" + person.lower().replace(" ", "_")
            nodes.setdefault(pid, {"type": "person", "name": person})
            edges.append((pid, "attended", mid))
    return {"nodes": nodes, "edges": edges}


def find_open_loops(meetings, today, lookback_days=1):
    """Tagged actions from the last `lookback_days` that no later meeting closes."""
    since = today - timedelta(days=lookback_days)
    opened = {}
    for m in meetings:
        d = date.fromisoformat(m["date"])
        if not (since <= d < today):
            continue
        for line in (m.get("notes") or "").splitlines():
            hit = ACTION_RE.search(line)
            if hit:
                opened[hit.group(1)] = {
                    "action_id": hit.group(1),
                    "text": hit.group(2).strip(),
                    "source_meeting": m["id"],
                    "initiative": m.get("initiative"),
                    "attendees": m.get("attendees", []),
                    "evidence": line.strip(),
                    "date": m["date"],
                }
    closed = set()
    for m in meetings:
        md = date.fromisoformat(m["date"])
        for hit in CLOSE_RE.finditer(m.get("notes") or ""):
            aid = hit.group(1)
            if aid in opened and md > date.fromisoformat(opened[aid]["date"]):
                closed.add(aid)
    return [v for k, v in opened.items() if k not in closed]


def rank_calendar(meetings, initiatives):
    """Order meetings by the impact of the initiative they serve (0 if none)."""
    impact = {i["id"]: i["impact"] for i in initiatives}
    rows = [{**m, "priority": impact.get(m.get("initiative"), 0)} for m in meetings]
    return sorted(rows, key=lambda r: (-r["priority"], r.get("start", "")))


def score_initiatives(initiatives, open_loops, today):
    """Score for next week's priorities: impact, deadline pressure, risk, loop load."""
    rows = []
    for ini in initiatives:
        days_left = (date.fromisoformat(ini["deadline"]) - today).days
        urgency = 3 if days_left <= 14 else 2 if days_left <= 30 else 1
        loops = sum(1 for loop in open_loops if loop.get("initiative") == ini["id"])
        risk = 2 if ini.get("status") == "at_risk" else 0
        score = ini["impact"] * 2 + urgency + risk + min(loops, 3) * 0.5
        rows.append({
            "id": ini["id"],
            "name": ini["name"],
            "score": score,
            "why": f"impact {ini['impact']}, due in {days_left}d, "
                   f"{ini.get('status', 'unknown')}, {loops} open loop(s)",
        })
    return sorted(rows, key=lambda r: -r["score"])
