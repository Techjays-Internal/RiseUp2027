"""Partial results for a run that is stopped early (Week 2: step/cost budget).

When the budget stops a run, the data the tools already returned is still in the graph state
(every ToolMessage is kept). `summarize_results` turns those results into short, readable
lines so the user gets what was found so far, clearly marked as PARTIAL, instead of losing it.
No model call is made: this is plain code over the stored tool results.
"""
import json

from langchain_core.messages import ToolMessage


def _codes(rows: list) -> str:
    return ", ".join(r.get("code", "?") for r in rows) or "none"


def summarize_result(name: str, content: str) -> str:
    """One line (or a few) per tool result. Unknown shapes fall back to a safe short form."""
    if content.startswith(("ERROR", "CANCELLED")):
        return f"{name}: {content.splitlines()[0][:160]}"
    body = content.split("\n", 1)[1] if content.startswith("SECURITY WARNING") else content
    try:
        d = json.loads(body)
    except ValueError:
        return f"{name}: (result could not be read)"
    if name == "get_training_status" and isinstance(d, dict):
        return (f"{d.get('employee')} ({d.get('emp_code')}): {d.get('total')} courses, "
                f"{len(d.get('completed', []))} completed ({_codes(d.get('completed', []))}), "
                f"{len(d.get('overdue', []))} overdue ({_codes(d.get('overdue', []))}), "
                f"{len(d.get('pending', []))} pending ({_codes(d.get('pending', []))}), "
                f"{len(d.get('pending_approval', []))} awaiting approval")
    if name == "get_my_team" and isinstance(d, list):
        people = "; ".join(f"{m['full_name']} ({m['emp_code']}): {m.get('overdue', 0)} overdue, "
                           f"{m.get('pending', 0)} pending" for m in d)
        return f"Your team ({len(d)} people): {people}"
    if name == "search_employees" and isinstance(d, dict):
        state = "complete list" if d.get("complete") else f"page {d.get('page')} of {d.get('pages')}"
        return f"Employee search: {d.get('total')} matching employees (showing {d.get('showing')}, {state})"
    if name == "get_employee_details" and isinstance(d, dict):
        p, t = d.get("profile", {}), d.get("training_summary", {})
        return (f"{p.get('full_name')} ({p.get('emp_code')}), {p.get('designation')}, {p.get('department')}: "
                + ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in t.items()))
    if name == "recommend_courses" and isinstance(d, dict):
        return f"Recommended for {d.get('employee')}: {_codes(d.get('recommended', []))}"
    if name == "list_courses" and isinstance(d, list):
        return f"Course catalogue: {len(d)} courses ({_codes(d)})"
    if isinstance(d, dict) and d.get("status"):
        return f"{name}: {d['status']}" + (f" for {d['employee']}" if isinstance(d.get("employee"), str) else "")
    return f"{name}: done"


def summarize_results(messages: list, names: dict[str, str]) -> list[str]:
    """Summaries of the tool results in `messages` (the current question), in order."""
    return [summarize_result(names.get(m.tool_call_id, m.name or "tool"), m.content)
            for m in messages if isinstance(m, ToolMessage) and isinstance(m.content, str)]
