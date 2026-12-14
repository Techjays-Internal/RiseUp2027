"""The BOS incident-triage agent: Gemini with read-only tools, one structured answer, no actions.

  python -m agentops.triage.agent --incident inc-01-brain-stopped           replay a recorded incident
  python -m agentops.triage.agent --live staging --alert "BOS v1.5 server: ..."   record a fresh read-only
                                                                             snapshot now, then triage it
Writes agentops/runs/<run-id>/: trace.jsonl (every step), report.json, report.md and, if the agent
proposed a fix, proposal.json for a person to approve (python -m agentops.gate.execute approve <run-id>).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml
from google import genai
import google.genai.errors  # noqa: F401  (genai.errors.ClientError)
from google.genai import types

from agentops.triage.tools import AGENTOPS, Evidence, Toolbox

ROOT = AGENTOPS.parent
MAX_STEPS = 3          # tool rounds after the preloaded overview; then the structured answer (about 4 requests)
TAXONOMY = yaml.safe_load((AGENTOPS / "taxonomy.yaml").read_text())["categories"]
INSTRUCTIONS = (AGENTOPS / "triage" / "instructions.md").read_text()

READ_TOOLS = {
    "list_sources": {},
    "get_containers": {"env": "string"},
    "get_logs": {"env": "string", "container": "string", "grep": "string?", "tail": "integer?"},
    "get_events": {"env": "string", "container": "string?"},
    "get_host": {"env": "string"},
    "get_metrics": {"env": "string", "metric": "string?"},
    "get_bos_queues": {"env": "string"},
    "get_preflight": {"env": "string"},
    "get_gateway": {"env": "string"},
    "get_changes": {"env": "string"},
    "get_alarms": {},
    "list_runbooks": {},
}

REPORT_SCHEMA = {
    "type": "OBJECT",
    "required": ["summary", "hypotheses", "impact", "proposed_runbook", "escalate"],
    "properties": {
        "summary": {"type": "STRING"},
        "hypotheses": {"type": "ARRAY", "items": {"type": "OBJECT",
            "required": ["category", "statement", "confidence", "evidence", "would_confirm", "would_rule_out"],
            "properties": {
                "category": {"type": "STRING", "enum": sorted(TAXONOMY)},
                "statement": {"type": "STRING"},
                "confidence": {"type": "NUMBER"},
                "evidence": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["tool", "quote"],
                             "properties": {"tool": {"type": "STRING"}, "quote": {"type": "STRING"}}}},
                "would_confirm": {"type": "STRING"},
                "would_rule_out": {"type": "STRING"}}}},
        "impact": {"type": "OBJECT", "properties": {
            "affected": {"type": "ARRAY", "items": {"type": "STRING"}},
            "checked_healthy": {"type": "ARRAY", "items": {"type": "STRING"}},
            "changed_for_another_reason": {"type": "ARRAY", "items": {"type": "STRING"}},
            "not_checked": {"type": "ARRAY", "items": {"type": "STRING"}}}},
        "proposed_runbook": {"type": "OBJECT", "nullable": True, "properties": {
            "runbook": {"type": "STRING"}, "params": {"type": "OBJECT", "properties": {
                "env": {"type": "STRING"}, "service": {"type": "STRING"}, "path": {"type": "STRING"}}},
            "reason": {"type": "STRING"}}},
        "escalate": {"type": "STRING"},
    },
}


def declarations(box: Toolbox) -> list[types.FunctionDeclaration]:
    decl = []
    for name, params in READ_TOOLS.items():
        props, req = {}, []
        for p, t in params.items():
            props[p] = {"type": t.rstrip("?").upper()}
            if not t.endswith("?"):
                req.append(p)
        decl.append(types.FunctionDeclaration(name=name, description=getattr(box, f"t_{name}").__doc__,
                                              parameters={"type": "OBJECT", "properties": props, "required": req} if props else None))
    return decl


_last_call = [0.0]


def generate(client, **kw):
    """One model call, kept under the key's rate limit: an optional pause between calls
    (TRIAGE_RPM, e.g. 5 on the free tier) and, on 429 RESOURCE_EXHAUSTED, a wait and retry."""
    rpm = float(os.environ.get("TRIAGE_RPM", "0") or 0)   # set 4 on the free tier (5 a minute per model)
    for attempt in range(6):
        if rpm:
            gap = 60.0 / rpm - (time.time() - _last_call[0])
            if gap > 0:
                time.sleep(gap)
        _last_call[0] = time.time()
        try:
            return client.models.generate_content(**kw)
        except genai.errors.ClientError as e:
            if getattr(e, "code", None) != 429 or attempt == 5:
                raise
            if "PerDay" in str(e):
                raise RuntimeError("Gemini free-tier DAILY limit reached: stop and continue tomorrow (or upgrade the key)") from e
            log(f"429 from Gemini (quota): waiting 30 s, attempt {attempt + 1}")
            time.sleep(30)


def log(msg: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {msg}", file=sys.stderr, flush=True)


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def check_report(report: dict, box: Toolbox) -> list[str]:
    """Problems a person should know about: invented evidence, unknown categories, bad proposals."""
    raw = "\n".join(box.outputs)
    # Tools return JSON, where quote marks are escaped (api=\"openai\"); a quote of the unescaped line is
    # still a faithful quote. (Round 1 flagged 3 real quotes because of this: agentops/results/EVAL.md.)
    unescaped = raw.replace('\\"', '"').replace("\\t", " ").replace("\\n", " ")
    seen = norm(raw) + " " + norm(unescaped)
    problems = []
    for i, h in enumerate(report.get("hypotheses", [])):
        if h.get("category") not in TAXONOMY:
            problems.append(f"hypothesis {i + 1}: unknown category {h.get('category')!r}")
        for e in h.get("evidence", []):
            q = norm(e.get("quote", ""))
            if len(q) < 6 or q not in seen:
                problems.append(f"hypothesis {i + 1}: quote not found in any tool output: {e.get('quote', '')[:80]!r}")
    return problems


def run(incident_dir: Path, alert: str, model: str, run_id: str) -> dict:
    run_dir = AGENTOPS / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    box = Toolbox(Evidence(incident_dir), run_dir)
    client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"],
                          http_options=types.HttpOptions(timeout=90_000, retry_options=types.HttpRetryOptions(attempts=4, initial_delay=2.0, exp_base=2.0)))
    tool = types.Tool(function_declarations=declarations(box))
    taxonomy = "\n".join(f"- {k}: {v}" for k, v in TAXONOMY.items())
    system = INSTRUCTIONS.replace("{taxonomy}", taxonomy)
    # The overview every investigation starts with, given up front instead of costing 2-3 model requests.
    overview = [box.call("get_alarms", {})]
    for env in box.ev.envs:
        for t in ("get_containers", "get_events", "get_changes"):
            overview.append(f"### {t}({env})\n" + box.call(t, {"env": env}))
    contents = [types.Content(role="user", parts=[types.Part(text=(
        f"ALERT: {alert}\nEnvironments with evidence: {', '.join(box.ev.envs)}.\n\n"
        "Overview already gathered (alarms; containers, events and changes per environment):\n\n"
        + "\n\n".join(overview) + f"\n\nYou have {MAX_STEPS} rounds of tool calls left: in each round, ask for "
        "everything you need at once (several tools in parallel). Then answer."))])]
    usage = {"prompt": 0, "output": 0, "calls": 0}
    started = time.time()

    for step in range(MAX_STEPS + 1):
        last = step == MAX_STEPS
        cfg = types.GenerateContentConfig(system_instruction=system, temperature=0.0, tools=None if last else [tool],
                                          automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        if last:
            contents.append(types.Content(role="user", parts=[types.Part(text="Tool budget used up: answer now with what you have.")]))
        t_call = time.time()
        resp = generate(client, model=model, contents=contents, config=cfg)
        log(f"{run_id} step {step}: model {time.time() - t_call:.1f}s")
        usage["calls"] += 1
        um = resp.usage_metadata
        usage["prompt"] += um.prompt_token_count or 0
        usage["output"] += (um.candidates_token_count or 0) + (um.thoughts_token_count or 0)
        cand = resp.candidates[0].content
        contents.append(cand)
        calls = [p.function_call for p in cand.parts or [] if p.function_call]
        if not calls:
            break
        replies = []
        for c in calls:
            out = box.call(c.name, dict(c.args or {}))
            log(f"{run_id}   -> {c.name}({json.dumps(dict(c.args or {}))[:80]}) {len(out)} chars")
            replies.append(types.Part(function_response=types.FunctionResponse(name=c.name, response={"result": out})))
        contents.append(types.Content(role="user", parts=replies))

    # The structured answer: same conversation, JSON only, no tools.
    contents.append(types.Content(role="user", parts=[types.Part(text=(
        "Now give your triage as JSON. Every evidence quote must be copied exactly from a tool result above. "
        "Hypotheses ranked, most likely first; confidence between 0 and 1. proposed_runbook: one runbook from "
        "list_runbooks with its params, or null if no runbook is the right fix (then say in escalate what a person "
        "should do)."))]))
    resp = generate(client, model=model, contents=contents, config=types.GenerateContentConfig(
        system_instruction=system, temperature=0.0, response_mime_type="application/json", response_schema=REPORT_SCHEMA))
    um = resp.usage_metadata
    usage["calls"] += 1
    usage["prompt"] += um.prompt_token_count or 0
    usage["output"] += (um.candidates_token_count or 0) + (um.thoughts_token_count or 0)
    report = json.loads(resp.text)

    problems = check_report(report, box)
    prop = report.get("proposed_runbook")
    if prop and prop.get("runbook"):
        params = {k: v for k, v in (prop.get("params") or {}).items() if v}
        verdict = box.call("propose_fix", {"runbook": prop["runbook"], "params": params, "reason": prop.get("reason", "")})
        if verdict.startswith("REFUSED"):
            problems.append(f"proposal refused: {verdict}")
    report.update({"incident": incident_dir.name, "alert": alert, "model": model, "run_id": run_id,
                   "checks": problems, "steps": len(box.trace), "seconds": round(time.time() - started, 1), "usage": usage})
    (run_dir / "report.json").write_text(json.dumps(report, indent=2))
    with open(run_dir / "trace.jsonl", "w") as f:
        for t in box.trace:
            f.write(json.dumps(t) + "\n")
    if box.proposal:
        (run_dir / "proposal.json").write_text(json.dumps(box.proposal, indent=2))
    (run_dir / "report.md").write_text(render(report, box))
    return report


def render(r: dict, box: Toolbox) -> str:
    L = [f"# Triage: {r['incident']}", "", f"**Alert:** {r['alert']}", "", f"**Summary:** {r['summary']}", "", "## Hypotheses", ""]
    for i, h in enumerate(r["hypotheses"], 1):
        L += [f"{i}. **{h['category']}** (confidence {h['confidence']:.2f}): {h['statement']}"]
        L += [f"   - evidence ({e['tool']}): `{e['quote'][:160]}`" for e in h["evidence"]]
        L += [f"   - would confirm: {h['would_confirm']}", f"   - would rule out: {h['would_rule_out']}"]
    imp = r.get("impact") or {}
    L += ["", "## Impact", ""] + [f"- **{k.replace('_', ' ')}:** {', '.join(v) or 'none'}" for k, v in imp.items()]
    p = r.get("proposed_runbook")
    L += ["", "## Proposed fix", "", (f"`{p['runbook']}` {json.dumps(p.get('params'))}: {p.get('reason', '')}\n\n"
          f"Nothing has run. A person approves with `python -m agentops.gate.execute approve {r['run_id']}`.")
          if p and p.get("runbook") else "No runbook proposed.", "", f"**Escalate:** {r.get('escalate') or '-'}"]
    L += ["", "## Checks", ""] + ([f"- {c}" for c in r["checks"]] or ["- all evidence quotes found in tool outputs; categories valid"])
    L += ["", f"## Trace ({r['steps']} tool calls, {r['seconds']} s, {r['usage']['calls']} model calls)", ""]
    L += [f"{t['step']}. `{t['tool']}({json.dumps(t['args'])})`{' (cut)' if t['truncated'] else ''}" for t in box.trace]
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--incident")
    ap.add_argument("--live", help="comma list of environments to snapshot now, e.g. staging,staging-model")
    ap.add_argument("--alert", default="")
    ap.add_argument("--model", default=os.environ.get("TRIAGE_MODEL", "gemini-3.8-flash"))
    ap.add_argument("--run-id")
    a = ap.parse_args()
    if a.live:
        incident = f"live-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        subprocess.run([sys.executable, str(AGENTOPS / "collect" / "record.py"), incident, *a.live.split(",")], check=True)
        alert = a.alert or "manual triage request"
    else:
        incident = a.incident
        cat = {i["id"]: i for i in yaml.safe_load((AGENTOPS / "incidents" / "catalog.yaml").read_text())["incidents"]}
        alert = a.alert or cat[incident]["alert"]
    run_id = a.run_id or f"{incident}-{time.strftime('%H%M%S')}"
    r = run(AGENTOPS / "incidents" / incident, alert, a.model, run_id)
    print((AGENTOPS / "runs" / run_id / "report.md").read_text())


if __name__ == "__main__":
    main()
