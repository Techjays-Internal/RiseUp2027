"""Zero-token quality checks that read a finished run (its result and its trace file).

- evidence_grounding: every file and line an AFFECTED verdict cites exists, and the cited line
  really shows what the verdict quotes (or one of the notice's search terms).
- trajectory: the agent took a sensible path: parse first, search before judging, the model only
  for projects with hits, no repeated tool calls, no wasted model calls, a reasonable step count.
"""

import json
from pathlib import Path

from cia import config

WINDOW = 2  # a cited line may be off by this many lines and still count as grounded
WASTE_MARKERS = ("evidence check", "verdict validation", "invalid JSON from model")


def _norm(text: str) -> str:
    return " ".join(str(text).split()).lower()


def evidence_grounding(result: dict, projects_dir: Path | None = None) -> tuple[int, int, list[str]]:
    """Return (grounded, total, problems) over the evidence of all AFFECTED verdicts."""
    root = projects_dir or config.PROJECTS_DIR
    terms = [_norm(t) for t in ((result.get("notice") or {}).get("search_terms") or []) if t.strip()]
    ok = total = 0
    problems = []
    for v in result.get("verdicts", []):
        if v["status"] != "AFFECTED":
            continue
        for ev in v.get("evidence", []):
            total += 1
            where = f"{v['project']}/{ev['file']}:{ev.get('line')}"
            path = root / v["project"] / str(ev["file"]).replace("\\", "/").removeprefix("./")
            if not path.is_file():
                problems.append(f"{where}: file does not exist")
                continue
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            line = ev.get("line")
            if line is None:
                window = lines
            elif not 1 <= line <= len(lines):
                problems.append(f"{where}: line does not exist ({len(lines)} lines)")
                continue
            else:
                window = lines[max(0, line - 1 - WINDOW): line + WINDOW]
            text = _norm("\n".join(window))
            snippet = _norm(ev.get("snippet", ""))
            if (snippet and (snippet[:40] in text or any(_norm(x) and _norm(x) in snippet for x in window))) \
                    or any(t in text for t in terms):
                ok += 1
            else:
                problems.append(f"{where}: cited line does not show the quoted code or a search term")
    return ok, total, problems


def load_trace(trace_file: str) -> dict:
    return json.loads(Path(trace_file).read_text(encoding="utf-8"))


def trajectory(trace: dict) -> dict[str, bool]:
    """Path checks for one graph-agent run. Every value True means the path was sensible."""
    ev = trace["events"]
    llm = [e for e in ev if e["type"] == "llm" and not e.get("error")]
    tools = [e for e in ev if e["type"] == "tool"]
    searches = [e for e in tools if e["node"] == "tool:search_code"]
    judges = [e for e in llm if e["node"].startswith("judge:")]
    hit_projects = {e["input"]["project"] for e in searches
                    if isinstance(e.get("output"), dict) and e["output"].get("hits")}
    judged = {e["node"].split(":", 1)[1] for e in judges}
    tool_keys = [(e["node"], json.dumps(e.get("input"), sort_keys=True)) for e in tools]
    waste = [e for e in ev if e["type"] == "guard" and e["node"].startswith("judge:")
             and any(m in str(e.get("input")) for m in WASTE_MARKERS)]
    waste += [e for e in ev if e["type"] == "guard" and "repeated read" in str(e.get("error"))]
    first_tool = min((e["step"] for e in tools), default=10**9)
    return {
        "parse_first": bool(llm) and llm[0]["node"] == "parse_notice" and llm[0]["step"] < first_tool,
        "search_before_judge": not judges or not searches
        or max(e["step"] for e in searches) < min(e["step"] for e in judges),
        "model_only_where_hits": judged <= hit_projects,
        "no_repeated_tool_calls": len(tool_keys) == len(set(tool_keys)),
        "no_wasted_model_calls": not waste,
        "within_step_budget": len(llm) <= 1 + 2 * len(judged),
    }


def trajectory_score(traces: list[dict]) -> dict:
    """Aggregate path checks over several runs: share of checks passed, plus failures by name."""
    passed = total = 0
    failures: dict[str, int] = {}
    for t in traces:
        for name, ok in trajectory(t).items():
            total += 1
            passed += ok
            if not ok:
                failures[name] = failures.get(name, 0) + 1
    return {"passed": passed, "total": total, "failures": failures}
