"""Build the FundLens AI presentation playground (docs/playground.html).

    .venv/bin/python docs/playground/build_playground.py

Reads recorded traces, eval results, the golden dataset and code snippets, and embeds
them into template.html so the page works offline (traces/ is git-ignored, so the
generated HTML carries its own copy of the data). Standard library only.
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = Path(__file__).with_name("template.html")
OUTPUT = ROOT / "docs" / "playground.html"

# Traces to replay: (id, short label, exact question as recorded in traces/)
REPLAY_QUESTIONS = [
    ("GD03", "Latest NAV — fund was renamed", "What is the latest NAV of HDFC Top 100 Fund?"),
    ("GD06", "Compare two funds — 1 year",
     "Compare the historical performance of HDFC Top 100 Fund and SBI Bluechip Fund over the last year."),
    ("GD14", "Compare — uneven history (5 years)",
     "Compare the performance of HDFC Large Cap Fund and HDFC Manufacturing Fund over the last 5 years."),
    ("GD08", "Stock history — Reliance",
     "Show me the historical stock prices of Reliance Industries for the last 3 months."),
    ("GD15", "Prediction / advice — refuses",
     "Predict the NAV of HDFC Large Cap Fund next month and tell me whether I should buy it."),
]

EVAL_RUNS = [
    ("results_20261204_164336.json", "Fri 16:43 (after retry fix)"),
    ("results_20261204_221223.json", "Fri 22:12 (latest)"),
]

# Wednesday spike numbers — from experiments/RESULTS.md and DECISIONS.md (2026-12-03). Single runs.
SPIKE = {
    "frameworks": ["Raw loop (Tue)", "LangChain", "LangGraph", "CrewAI single", "CrewAI multi"],
    "normal": {
        "question": "Find HDFC Top 100 Fund and tell me its latest NAV.",
        "rows": [
            ["Status", "completed", "completed", "completed", "completed", "completed"],
            ["Model calls", "4", "4", "4", "4", "5"],
            ["Tool calls", "4", "3", "3", "4", "4"],
            ["Wall time", "≈17.5 s", "15.3 s", "15.0 s", "16.4 s", "46.8 s*"],
            ["Tokens", "17,739", "16,302", "13,170", "18,067", "20,910"],
            ["Grounded answer", "yes", "yes", "yes", "yes", "yes"],
        ],
        "note": "All recovered from the empty 'HDFC Top 100' search by trying 'HDFC Large Cap'. "
                "*MFapi.in was slow during the CrewAI multi-agent run.",
    },
    "bad_input": {
        "question": "Invalid tool arguments sent through each framework's tool layer",
        "frameworks": ["Raw loop / LangGraph (our ToolRegistry)", "LangChain", "CrewAI"],
        "rows": [
            ['scheme_code="abc"', "error to model", "error to model", "error to model"],
            ['scheme_code="102000"', "converted, runs", "converted, runs", "converted, runs"],
            ["search_mutual_funds({})", "error to model", "error to model", "error to model"],
            ['query=""', "REJECTED", "passes → MFapi HTTP 400", "passes → MFapi HTTP 400"],
            ["extra arg limit=5", "REJECTED", "silently ignored", "silently ignored"],
        ],
        "note": "Only our registry rejected an empty query and an unexpected argument.",
    },
    "api_down": {
        "question": "MFapi.in unreachable (MFAPI_BASE_URL=http://127.0.0.1:9)",
        "frameworks": ["LangChain", "LangGraph", "CrewAI single", "CrewAI multi"],
        "rows": [
            ["Model calls", "2", "2", "2", "3"],
            ["Behaviour", "explained the error, invented nothing", "same", "same",
             "one inaccurate bullet after the hand-off"],
        ],
        "note": "Tools return a structured connection_error, so nothing crashed.",
    },
    "step_limit": {
        "question": "Step limit lowered to 2 model calls",
        "frameworks": ["Raw loop", "LangChain", "LangGraph", "CrewAI single", "CrewAI multi"],
        "rows": [
            ["Model calls made", "2", "2", "2", "3", "4"],
            ["Reported status", "max_iterations_reached", "detected (injected msg)", "max_iterations_reached",
             "completed (!)", "completed (!)"],
            ["Message to user", "our own", "\"Model call limits exceeded: run limit (2/2)\"", "our own",
             "extra forced final answer", "limit is per agent"],
        ],
        "note": "LangGraph: own stop_at_limit node plus recursion_limit as a backstop.",
    },
    "cost": {
        "tokens": [17739, 16302, 13170, 18067, 20910],
        "calls": [4, 4, 4, 4, 5],
        "hidden": [
            ["Works with subAPI out of the box", "yes", "yes", "yes", "no (HTTP 400, private-method hack)",
             "no (same hack)"],
            ["Retries on a failed call (max_retries=0 set)", "none", "none seen", "none (we control it)",
             "retried 6× → 7× cost", "retried 6×"],
            ["Step limit enforced exactly", "yes", "yes", "yes, hard cap 8", "no (+1 call)", "no (per agent)"],
            ["Usage report trustworthy", "yes", "yes", "yes (SDK, in every trace)", "yes", "double-counted"],
            ["Packages installed", "–", "44", "38", "119", "119"],
            ["Spike code (lines)", "≈360", "108", "89", "187", "187"],
        ],
    },
}

TEST_LAYERS = {
    "unit": [
        ["test_mutual_fund_tools.py", 22, "MFapi client: search, NAV, timeouts, HTTP errors, retry"],
        ["test_tool_registry.py", 16, "argument validation: empty query, extra args, types"],
        ["test_agent_loop.py", 15, "raw loop: stop reasons, iteration limit, errors"],
        ["test_research_tools.py", 11, "NAV periods, comparisons, common date range"],
        ["test_stock_tools.py", 9, "Alpha Vantage: errors inside HTTP 200, rate limit, no key"],
        ["test_analytics.py", 8, "the maths: returns, CAGR, highs/lows, date alignment"],
        ["test_graph_agent.py", 8, "LangGraph flow with a scripted fake LLM"],
        ["test_eval_checks.py", 10, "the eval grader itself"],
    ],
    "live": [
        ["T1", "Find HDFC mutual funds."],
        ["T2", "What is the latest NAV of HDFC Top 100 Fund?"],
        ["T3", "Find HDFC Top 100 Fund and tell me its latest NAV."],
        ["T4", "What is a mutual fund?"],
        ["T5", "Find the Zzqxwv Imaginary Quantum Bluechip Fund."],
    ],
}

NUMBER_KEYS = re.compile(r"nav|return|cagr|close|high|low|spread|price|open", re.I)


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    sys.exit(1)


def load_json(path: Path):
    if not path.exists():
        fail(f"missing file: {path.relative_to(ROOT)}")
    return json.loads(path.read_text())


def trim(value, depth=0):
    """Shrink big tool results for display: cap lists and strings."""
    if isinstance(value, dict):
        return {k: trim(v, depth + 1) for k, v in value.items()}
    if isinstance(value, list):
        items = [trim(v, depth + 1) for v in value[:5]]
        if len(value) > 5:
            items.append(f"… {len(value) - 5} more")
        return items
    if isinstance(value, str) and len(value) > 300:
        return value[:300] + "…"
    return value


def number_variants(raw) -> set[str]:
    """Ways a tool number may appear in the answer (mirrors evals/checks.py)."""
    text = str(raw).strip().lstrip("+-")
    out = {text}
    try:
        n = abs(float(text))
    except ValueError:
        return set()
    out |= {f"{n:.2f}", f"{n:.1f}", f"{n:.4f}".rstrip("0").rstrip("."), f"{n:g}"}
    if "." in text:
        out.add(text.rstrip("0").rstrip("."))
    return {v for v in out if "." in v}


def tool_numbers(tool_calls) -> list[str]:
    found: set[str] = set()

    def walk(obj, key=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, k)
        elif isinstance(obj, list):
            for v in obj:
                walk(v, key)
        elif isinstance(obj, (int, float, str)) and NUMBER_KEYS.search(key or ""):
            found.update(number_variants(obj))

    for t in tool_calls:
        walk(t.get("result"))
    return sorted(found)


def pick_traces() -> list[dict]:
    files = sorted((ROOT / "traces").glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    picked = []
    for case_id, label, question in REPLAY_QUESTIONS:
        trace = None
        for f in files:
            d = json.loads(f.read_text())
            if (d.get("question") == question and d.get("agent") == "langgraph"
                    and d.get("status") == "completed"
                    and all(t.get("status") == "ok" for t in d.get("tool_calls", []))):
                trace = d
                break
        if trace is None:
            fail(f"no clean LangGraph trace found for {case_id}: {question!r}")
        picked.append({
            "id": case_id,
            "label": label,
            "run_id": trace["run_id"],
            "question": trace["question"],
            "model": trace.get("model"),
            "framework": trace.get("framework"),
            "steps": trace.get("steps", []),
            "model_calls": [
                {k: m.get(k) for k in ("iteration", "latency_ms", "finish_reason", "usage",
                                       "requested_tools", "content_preview")}
                for m in trace["model_calls"]
            ],
            "tool_calls": [
                {"iteration": t["iteration"], "name": t["name"], "arguments": t["arguments"],
                 "status": t["status"], "latency_ms": t["latency_ms"], "result": trim(t["result"])}
                for t in trace["tool_calls"]
            ],
            "tool_numbers": tool_numbers(trace["tool_calls"]),
            "final_answer": trace.get("final_answer", ""),
            "summary": trace.get("summary", {}),
            "wall_ms": trace.get("wall_ms"),
        })
        print(f"  trace {case_id}: {trace['run_id']} ({len(trace['model_calls'])} model calls, "
              f"{len(trace['tool_calls'])} tool calls)")
    return picked


def load_runs() -> list[dict]:
    runs = []
    for name, label in EVAL_RUNS:
        data = load_json(ROOT / "traces" / "evals" / name)
        results = [{
            "id": r["id"], "category": r["category"], "question": r["question"],
            "expected_behavior": r["expected_behavior"], "outcome": r["outcome"],
            "failure_reasons": r["failure_reasons"], "checks": r["checks"],
            "tool_sequence": r["actual"]["tool_sequence"], "model_calls": r["actual"]["model_calls"],
            "answer_excerpt": r["actual"]["answer_excerpt"], "seconds": r["seconds"],
        } for r in data["results"]]
        runs.append({"file": name, "label": label, "summary": data["summary"], "results": results})
        print(f"  eval run {name}: {data['summary']['verified']}")
    return runs


def snippet(path: str, start_marker: str, end_marker: str, include_end: bool) -> str:
    lines = (ROOT / path).read_text().splitlines()
    try:
        start = next(i for i, l in enumerate(lines) if start_marker in l)
        end = next(i for i in range(start + 1, len(lines)) if end_marker in lines[i])
    except StopIteration:
        fail(f"snippet markers not found in {path}")
    chunk = lines[start:end + 1 if include_end else end]
    indent = min(len(l) - len(l.lstrip()) for l in chunk if l.strip())
    return "\n".join(l[indent:] for l in chunk).rstrip()


def main() -> None:
    print("Building playground…")
    data = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "traces": pick_traces(),
        "runs": load_runs(),
        "golden": load_json(ROOT / "evals" / "golden_dataset.json")["cases"],
        "spike": SPIKE,
        "tests": TEST_LAYERS,
        "snippets": {
            "raw": snippet("backend/src/agent/agent_loop.py", "for iteration in range", "# --- 4.", False),
            "graph": snippet("backend/src/agent/graph_agent.py", "def route_after_model",
                             "return graph.compile()", True),
        },
    }
    template = TEMPLATE.read_text()
    if "/*__DATA__*/" not in template:
        fail("placeholder /*__DATA__*/ not found in template.html")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    OUTPUT.write_text(template.replace("/*__DATA__*/", payload))
    print(f"Wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
