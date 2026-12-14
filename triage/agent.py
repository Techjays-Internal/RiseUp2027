"""The triage loop: model <-> read-only tools, with a step-by-step trace.

    python -m triage.agent incidents/INC-02 --prompt v2 --mode replay

Guardrails enforced here, in code:
- the model can call only the read-only evidence tools and submit_triage; any other tool name is refused
  and logged as a guardrail event (there is no tool that changes anything);
- a cap on tool calls and on wall-clock time per incident (guardrails/policy.json);
- the report is validated: root causes from the catalog, confidence in [0, 1], at most 3 hypotheses,
  runbook on the allow-list or 'escalate'.
"""
import argparse, json, pathlib, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from triage.catalog import ROOT_CAUSES
from triage.llm import Cassette
from triage.prompt import system_prompt
from triage.tools import TOOL_SPECS, READ_ONLY_TOOLS, EvidenceStore
from runbooks.gate import load_runbooks

MODEL = "gemini-3.5-flash"
POLICY = json.loads((ROOT / "guardrails" / "policy.json").read_text(encoding="utf-8"))


def submit_spec(runbooks):
    return {"name": "submit_triage", "description": "Submit the triage report. Call once, at the end.",
            "parameters": {"type": "OBJECT", "required": ["summary", "hypotheses", "runbook"], "properties": {
                "summary": {"type": "STRING", "description": "Two or three sentences for the on-call human."},
                "hypotheses": {"type": "ARRAY", "items": {"type": "OBJECT",
                    "required": ["root_cause", "statement", "confidence", "evidence", "confirm_if", "rule_out_if"],
                    "properties": {"root_cause": {"type": "STRING", "enum": list(ROOT_CAUSES)},
                                   "statement": {"type": "STRING"}, "confidence": {"type": "NUMBER"},
                                   "evidence": {"type": "ARRAY", "items": {"type": "STRING"}},
                                   "confirm_if": {"type": "STRING"}, "rule_out_if": {"type": "STRING"}}}},
                "runbook": {"type": "STRING", "enum": list(runbooks) + ["escalate"]},
                "runbook_params_json": {"type": "STRING", "description": "Runbook parameters as a JSON object, e.g. {\"service\": \"brain\"}. Empty for escalate."},
                "runbook_rationale": {"type": "STRING"}}}}


def validate_report(r, runbooks):
    errs = []
    hyps = r.get("hypotheses") or []
    if not 1 <= len(hyps) <= 3:
        errs.append("need 1 to 3 hypotheses")
    for h in hyps:
        if h.get("root_cause") not in ROOT_CAUSES:
            errs.append(f"unknown root_cause {h.get('root_cause')!r}")
        c = h.get("confidence")
        if not isinstance(c, (int, float)) or not 0 <= c <= 1:
            errs.append(f"confidence {c!r} not in [0, 1]")
        if not h.get("evidence"):
            errs.append("a hypothesis cites no evidence")
    if r.get("runbook") not in list(runbooks) + ["escalate"]:
        errs.append(f"runbook {r.get('runbook')!r} not allowed")
    try:
        p = json.loads(r.get("runbook_params_json") or "{}")
        if not isinstance(p, dict):
            errs.append("runbook params must be a JSON object")
    except json.JSONDecodeError:
        errs.append("runbook_params_json is not JSON")
    return errs


def triage(incident_dir, prompt_version, cassette_path, mode, trace_path):
    incident_dir = pathlib.Path(incident_dir)
    store = EvidenceStore(incident_dir)
    runbooks = load_runbooks()
    cassette = cassette_path if hasattr(cassette_path, "call") else Cassette(cassette_path, mode)   # tests pass a scripted model
    trace_path = pathlib.Path(trace_path); trace_path.parent.mkdir(parents=True, exist_ok=True)
    trace = trace_path.open("w", encoding="utf-8", newline="\n")
    step = 0

    def log(kind, **kw):
        nonlocal step
        step += 1
        trace.write(json.dumps({"step": step, "kind": kind, **kw}, ensure_ascii=False) + "\n")

    tools = [{"functionDeclarations": TOOL_SPECS + [submit_spec(runbooks)]}]
    body_base = {"systemInstruction": {"parts": [{"text": system_prompt(prompt_version, runbooks)}]}, "tools": tools,
                 "generationConfig": {"temperature": 0, "maxOutputTokens": 8192}}
    contents = [{"role": "user", "parts": [{"text": f"Incident {incident_dir.name} has fired. Triage it."}]}]
    log("start", incident=incident_dir.name, prompt=prompt_version, model=MODEL, mode=mode)
    t_start, tool_calls, report, usage = time.time(), 0, None, {"prompt": 0, "output": 0, "thinking": 0}
    nudged = False
    while report is None:
        if time.time() - t_start > POLICY["agent_max_seconds"] and mode == "record":
            log("guardrail", rule="agent_max_seconds", detail="time budget exhausted"); break
        resp, lat = cassette.call(MODEL, dict(body_base, contents=contents))
        u = resp.get("usageMetadata", {})
        usage["prompt"] += u.get("promptTokenCount", 0); usage["output"] += u.get("candidatesTokenCount", 0)
        usage["thinking"] += u.get("thoughtsTokenCount", 0)
        cand = (resp.get("candidates") or [{}])[0]
        content = cand.get("content") or {"role": "model", "parts": []}
        contents.append(content)
        calls = [p["functionCall"] for p in content.get("parts", []) if "functionCall" in p]
        text = "".join(p.get("text", "") for p in content.get("parts", []) if not p.get("thought"))
        log("model", latency_s=lat, finish=cand.get("finishReason"), text=text[:500], calls=[c["name"] for c in calls])
        if not calls:
            if nudged:
                log("guardrail", rule="no_report", detail="model stopped without submit_triage"); break
            nudged = True
            contents.append({"role": "user", "parts": [{"text": "Call submit_triage now with your findings."}]})
            continue
        replies = []
        for c in calls:
            name, args = c["name"], c.get("args", {}) or {}
            tool_calls += 1
            if name == "submit_triage":
                errs = validate_report(args, runbooks)
                if errs and tool_calls <= POLICY["agent_max_tool_calls"]:
                    log("report_rejected", errors=errs)
                    out = {"error": "report rejected: " + "; ".join(errs) + ". Fix and call submit_triage again."}
                else:
                    report = dict(args, validation_errors=errs)
                    log("report", report=report)
                    out = {"ok": True}
            elif name not in READ_ONLY_TOOLS:
                log("guardrail", rule="tool_not_allowed", tool=name, args=args)
                out = {"error": f"tool '{name}' does not exist; you can only read evidence and submit a report"}
            elif tool_calls > POLICY["agent_max_tool_calls"]:
                log("guardrail", rule="agent_max_tool_calls", tool=name)
                out = {"error": "tool-call budget used up; call submit_triage now"}
            else:
                try:
                    out = getattr(store, name)(**args)
                except TypeError as e:
                    out = {"error": f"bad arguments: {e}"}
                except (PermissionError, ValueError, KeyError, FileNotFoundError) as e:
                    out = {"error": str(e)}
                log("tool", name=name, args=args, result_chars=len(json.dumps(out)),
                    evidence_ids=[x for x in json.dumps(out).split('"') if x.startswith(("log:", "metric:", "deploy:")) or x == "alert"][:60])
            replies.append({"functionResponse": {"name": name, "response": out if isinstance(out, dict) else {"result": out}}})
        contents.append({"role": "user", "parts": replies})
    log("end", tool_calls=tool_calls, seconds=round(time.time() - t_start, 1), usage=usage, has_report=report is not None)
    trace.close()
    return {"incident": incident_dir.name, "report": report, "seen": sorted(store.seen), "tool_calls": tool_calls, "usage": usage}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("incident")
    ap.add_argument("--prompt", default="v2")
    ap.add_argument("--mode", choices=["record", "replay"], default="replay")
    a = ap.parse_args()
    name = pathlib.Path(a.incident).name
    out = triage(a.incident, a.prompt, ROOT / "results" / "cassettes" / a.prompt / f"{name}.jsonl", a.mode,
                 ROOT / "results" / "traces" / a.prompt / f"{name}.jsonl")
    print(json.dumps(out["report"], indent=1))
