"""A second model call that reads each claim next to its quotes and says whether the quotes
support it. It only WARNS: its verdict on the accepted report is shown to the reader and changes
nothing.

An experiment, off by default (--judge-gate): the desk can show a report to the judge before
accepting it and send it back to the agent once (Desk._ask_judge). Planned for week 2.

Why it exists: code can prove a quote is in the article. Code cannot tell that the claim
sentence says more than the quote does, or the opposite. See README, Results, section 2.

Why it only warns: this judge is itself a model, measured on 18 pairs only
(evals/check_judge.py). Until it is measured on more, its verdict is advice to the reader.
"""
from __future__ import annotations

from . import llm

SYSTEM = """You check whether quotes support a claim. You are strict.

For each numbered item you get one claim and the quotes offered as evidence for it.
Answer supported = true only if the quotes, taken together, state everything the claim states.

Answer supported = false if the claim:
- says the opposite of a quote
- changes a number, date, place or name
- changes who said or did something
- is more certain than the quote (suspected, believed or alleged becomes confirmed)
- is wider than the quote (one place or person becomes many)
- adds a cause, motive or detail the quotes do not contain

Judge only from the quotes given. Do not use outside knowledge. A claim may be true in the world and still not be supported by these quotes.
Reply with one call to submit_verdicts covering every item."""

TOOL = [{"type": "function", "function": {
    "name": "submit_verdicts",
    "description": "One verdict per item.",
    "parameters": {"type": "object", "properties": {
        "verdicts": {"type": "array", "items": {"type": "object", "properties": {
            "n": {"type": "integer"},
            "supported": {"type": "boolean"},
            "reason": {"type": "string", "description": "One short sentence."}},
            "required": ["n", "supported", "reason"]}}},
        "required": ["verdicts"]}}}]


def judge(items: list[dict], tracer=None) -> dict[int, dict]:
    """items: [{"n": 1, "claim": "...", "quotes": ["...", ...]}]. Returns {n: {"supported", "reason"}}.
    Items the model did not answer are simply absent: the caller must treat them as not judged."""
    if not items:
        return {}
    body = "\n\n".join(f"Item {it['n']}\nClaim: {it['claim']}\n" + "\n".join(f"Quote: \"{q}\"" for q in it["quotes"])
                       for it in items)
    r = llm.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": body}],
                 tools=TOOL, tool_choice="required")
    out = {}
    for tc in r["tool_calls"]:
        for v in tc["args"].get("verdicts") or []:
            if isinstance(v, dict) and isinstance(v.get("n"), int) and isinstance(v.get("supported"), bool):
                out[v["n"]] = {"supported": v["supported"], "reason": str(v.get("reason", ""))[:200]}
    if tracer:
        tracer.log("model", "judge", {"items": len(items), "judged": len(out),
                                      "not_supported": [n for n, v in out.items() if not v["supported"]]},
                   r["usage"], r["latency_ms"])
    return out


def review(report: dict, tracer=None) -> dict:
    """Add a judge verdict to every claim in an accepted report. Never changes status or sections."""
    claims = report.get("agreed", []) + report.get("single_source", [])
    items = [{"n": i, "claim": c["claim"], "quotes": [e["quote"] for e in c["evidence"]]}
             for i, c in enumerate(claims, 1)]
    try:
        verdicts = judge(items, tracer)
    except llm.LLMError as e:
        report["judge"] = {"ran": False, "error": str(e)[:200]}
        return report
    for i, c in enumerate(claims, 1):
        v = verdicts.get(i)
        c["judge"] = "not judged" if v is None else ("supported" if v["supported"] else "not supported")
        c["judge_reason"] = "" if v is None else v["reason"]
    report["judge"] = {"ran": True, "claims": len(claims), "judged": len(verdicts),
                       "not_supported": sum(1 for v in verdicts.values() if not v["supported"]),
                       "not_judged": len(claims) - len(verdicts)}
    return report
