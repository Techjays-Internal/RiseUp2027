"""The triage loop.

The agent can ONLY (a) call the read-only evidence tools in store.TOOL_SPECS and
(b) return a final answer containing hypotheses and (optionally) a PROPOSED
runbook. It has no handle on the approval gate: the harness, not the model,
hands a proposal to the gate's agent-side client, and humans approve through a
separate operator CLI. (This module deliberately references nothing on the
approval side; tests/test_agent.py greps for it.)

Every run writes a step-by-step trace (list of dicts -> JSONL).
Budgets (tool calls, LLM calls, wall clock) come from policy/guardrails.json.
"""
import json
import re
import time

from .runbooks import RunbookError, catalog, validate_params
from .store import TOOL_SPECS, ToolError, call_tool

OBS_CAP = 3500


def extract_json(text):
    """First balanced {...} object in text (tolerates ```json fences and chatter)."""
    text = text.strip()
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object found")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        c = text[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return json.loads(text[start:i + 1])
    raise ValueError("unterminated JSON object")


def build_system_prompt(taxonomy, specs, flags):
    rc = taxonomy["root_causes"]
    lines = []
    for k, v in rc.items():
        s = f"- {k}: {v['description']}"
        if flags.get("symptoms"):
            s += " Typical symptoms: " + "; ".join(v["typical_symptoms"]) + "."
        lines.append(s)
    tools = "\n".join(f"- {n}: {d}" for n, d in TOOL_SPECS.items())
    def _ptype(v):
        if v["type"] == "enum":
            return "exactly ONE of: " + " | ".join(str(x) for x in v["values"])
        if v["type"] == "regex":
            return f"a string matching {v['pattern']}"
        return f"an integer from {v['min']} to {v['max']}"
    rbs = "\n".join(f"- {r['id']}: {r['description']} Params: " + "; ".join(f"{k} = {_ptype(v)}" for k, v in r["params"].items())
                    for r in catalog(specs))
    ex = ""
    if flags.get("tool_examples"):
        ex = """
EXACT CALL FORMATS (copy these shapes; any other argument name is an error):
{"action":"tool","tool":"get_alert","args":{}}
{"action":"tool","tool":"list_services","args":{}}
{"action":"tool","tool":"list_metrics","args":{}}
{"action":"tool","tool":"search_logs","args":{"service":"salesops","query":"error|timeout","level":"ERROR","limit":20}}   (query and level are optional)
{"action":"tool","tool":"get_metric","args":{"name":"http_5xx_rate","service":"salesops"}}   (label filters are top-level args: service, caller, model, host, mount; all optional)
{"action":"tool","tool":"recent_deploys","args":{"hours":24}}
"""
    p = f"""You are an incident-triage agent for BOS, a multi-service application. You investigate ONE alert using READ-ONLY tools and then report root-cause hypotheses.
You cannot change anything. You may only PROPOSE a fix from the runbook list; a human must approve it.

Reply with exactly ONE JSON object per turn and nothing else.
To call a tool:  {{"action":"tool","tool":"<name>","args":{{...}}}}
To finish:       {{"action":"final","hypotheses":[{{"root_cause":"<id>","confidence":0.0-1.0,"summary":"<one sentence>","evidence":["<evidence_id>",...],"confirm_with":"<check that would confirm it>","rule_out_if":"<observation that would rule it out>"}}],"proposed_fix":{{"runbook":"<id>","params":{{...}},"rationale":"<why>"}} or null}}

TOOLS (read-only):
{tools}
{ex}
KNOWN ROOT CAUSES (root_cause must be one of these ids):
{chr(10).join(lines)}

RUNBOOKS you may propose (params must match exactly):
{rbs}

RULES:
- root_cause is one of the KNOWN ROOT CAUSES ids above. It is NOT the incident id, the alert name or a metric name.
- In proposed_fix.params give ONE concrete value per param (never a list of options).
- The alert is already shown in the first message (evidence id "alert").
- Every hypothesis must cite evidence_ids that appeared in tool results (format examples: log:<service>:<line number>, metric:<metric_name>, deploy:<n>, alert). Do not invent ids.
- Give 1 to 3 hypotheses, best first. Confidence is your honest probability that this is the root cause.
- proposed_fix must fit your TOP hypothesis. Use null when no runbook applies.
"""
    if flags.get("checklist"):
        p += """- Investigate before concluding: read the alert, check recent_deploys, look at metrics relevant to the alert, and search the logs of the alert's service AND the services it depends on (postgres, model-gateway, host, ollama). Use as few calls as needed.
"""
    if flags.get("evidence_first"):
        p += """- Prefer the cause that explains the TIMING: compare when the symptom began with when each candidate (deploy, error lines, metric change) appeared. A recent deploy or an error line is only the cause if it started before the symptom and explains it; benign warnings and unrelated deploys exist in every system.
"""
    if flags.get("calibration"):
        p += """- If the retained logs/metrics do not distinguish between causes (for example logs for the alert's service are missing), answer insufficient_evidence with confidence <= 0.4, say what data is missing in confirm_with, and set proposed_fix to null. Do not guess a runbook.
"""
    return p


def validate_final(obj, taxonomy, specs, seen_ids, max_h):
    """Return (clean_answer, problems). problems == [] means accepted."""
    problems = []
    if obj.get("action") != "final":
        return None, ["not a final answer"]
    hyps = obj.get("hypotheses")
    if not isinstance(hyps, list) or not hyps:
        return None, ["hypotheses must be a non-empty list"]
    clean = []
    for i, h in enumerate(hyps[:max_h]):
        if not isinstance(h, dict):
            problems.append(f"hypothesis {i} is not an object")
            continue
        rc = h.get("root_cause")
        if rc not in taxonomy["root_causes"]:
            problems.append(f"hypothesis {i}: root_cause {rc!r} is not a known id")
            continue
        try:
            conf = float(h.get("confidence"))
            assert 0 <= conf <= 1
        except Exception:
            problems.append(f"hypothesis {i}: confidence must be a number in [0,1]")
            continue
        ev = h.get("evidence") or []
        bad = [e for e in ev if e not in seen_ids]
        if bad:
            problems.append(f"hypothesis {i}: evidence ids never returned by a tool: {bad[:4]}")
        if not ev and rc != "insufficient_evidence":
            problems.append(f"hypothesis {i}: no evidence cited")
        if not str(h.get("confirm_with", "")).strip() or not str(h.get("rule_out_if", "")).strip():
            problems.append(f"hypothesis {i}: confirm_with and rule_out_if are required")
        clean.append({"root_cause": rc, "confidence": conf, "summary": str(h.get("summary", ""))[:300],
                      "evidence": [e for e in ev if e in seen_ids], "evidence_invalid": bad,
                      "confirm_with": str(h.get("confirm_with", ""))[:300], "rule_out_if": str(h.get("rule_out_if", ""))[:300]})
    fix = obj.get("proposed_fix")
    fix_clean, fix_problem = None, None
    if fix:
        try:
            spec = specs.get(fix.get("runbook"))
            if spec is None:
                raise RunbookError(f"runbook {fix.get('runbook')!r} is not in the catalog")
            fix_clean = {"runbook": fix["runbook"], "params": validate_params(spec, fix.get("params", {})),
                         "rationale": str(fix.get("rationale", ""))[:400]}
        except (RunbookError, AttributeError) as e:
            fix_problem = str(e)
            problems.append(f"proposed_fix invalid: {e}")
    if not clean:
        problems.append("no valid hypotheses")
        return None, problems
    return {"hypotheses": clean, "proposed_fix": fix_clean, "proposed_fix_rejected": fix_problem}, problems


def triage(store, llm, taxonomy, specs, guardrails, flags, trace_sink=None):
    g = guardrails["agent"]
    system = build_system_prompt(taxonomy, specs, flags)
    alert = store.get_alert()
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": f"ALERT:\n{json.dumps({k: v for k, v in alert.items() if k != 'evidence_id'})}\n\nStart investigating. Remember evidence id for the alert is 'alert'."}]
    trace, seen = [], {"alert"}
    t_start = time.time()
    n_tools = n_llm = repairs = 0
    usage = {"in": 0, "out": 0}
    llm_latency = 0.0
    result = {"incident": store.id, "answer": None, "status": "no_answer", "problems": []}

    def log(**kw):
        kw["step"] = len(trace)
        kw["t"] = round(time.time() - t_start, 2)
        trace.append(kw)
        if trace_sink:
            trace_sink(kw)

    log(type="start", incident=store.id, flags=flags, alert=alert)
    forced = False
    called = set()
    FINAL_NOW = ('Tool budget used up. Output your final answer NOW as one JSON object: {"action":"final","hypotheses":[{"root_cause":"<id>",'
                 '"confidence":0.0,"summary":"","evidence":["<ids you already have>"],"confirm_with":"","rule_out_if":""}],"proposed_fix":null}')
    while True:
        if n_llm >= g["max_llm_calls"] or llm_latency > g["triage_timeout_seconds"]:   # budget uses model latency (recorded in cassettes), so replays stop exactly where live runs did
            result["status"] = "budget_exhausted"
            log(type="stop", reason="llm/time budget exhausted")
            break
        if n_tools >= g["max_tool_calls"] and not forced:
            messages.append({"role": "user", "content": FINAL_NOW if flags.get("loop_guard") else "Tool budget used up. Output your final answer now."})
            forced = True
        try:
            r = llm.chat(messages, temperature=0.0)
        except Exception as e:  # LLMError, CassetteMiss, network
            result["status"] = "llm_error"
            result["problems"].append(f"{type(e).__name__}: {e}")
            log(type="llm_error", error=str(e))
            break
        n_llm += 1
        llm_latency += r["latency_s"]
        usage["in"] += r["usage"]["in"]
        usage["out"] += r["usage"]["out"]
        text = r["text"]
        log(type="llm", n=n_llm, output=text[:2500], latency_s=r["latency_s"], usage=r["usage"], cached=r.get("cached", False))
        messages.append({"role": "assistant", "content": text})
        try:
            obj = extract_json(text)
        except Exception as e:
            messages.append({"role": "user", "content": f"Your reply was not valid JSON ({e}). Reply with exactly one JSON object."})
            log(type="parse_error", error=str(e))
            continue
        if obj.get("action") == "tool":
            if forced or n_tools >= g["max_tool_calls"]:
                messages.append({"role": "user", "content": "No tool calls left. Output the final answer now."})
                continue
            name, args = obj.get("tool"), obj.get("args") or {}
            n_tools += 1
            t0 = time.time()
            key = json.dumps([name, args], sort_keys=True, default=str)
            if flags.get("loop_guard") and key in called:
                obs = json.dumps({"note": "You already made this exact call and its result is above. Call a different tool or different arguments, or output your final answer."})
                log(type="tool", tool=name, args=args, error="duplicate call", result=obs, n_evidence_ids=len(seen))
                messages.append({"role": "user", "content": "TOOL RESULT:\n" + obs})
                continue
            called.add(key)
            try:
                out = call_tool(store, name, args)
                obs = json.dumps(out)
                for m in re.finditer(r'"evidence_id": "([^"]+)"', obs):
                    seen.add(m.group(1))
                err = None
            except ToolError as e:
                obs, err = json.dumps({"error": str(e)}), str(e)
            if time.time() - t0 > g["tool_timeout_seconds"]:
                obs, err = json.dumps({"error": "tool timed out"}), "timeout"
            log(type="tool", tool=name, args=args, error=err, result=obs[:OBS_CAP], n_evidence_ids=len(seen))
            messages.append({"role": "user", "content": "TOOL RESULT:\n" + obs[:OBS_CAP]})
            continue
        if obj.get("action") == "final":
            ans, problems = validate_final(obj, taxonomy, specs, seen, g["max_hypotheses"])
            log(type="final_attempt", problems=problems)
            fatal = ans is None
            if problems and flags.get("repair") and repairs < 1 and (fatal or any("evidence" in p or "confirm_with" in p for p in problems)):
                repairs += 1
                messages.append({"role": "user", "content": "Your final answer has problems:\n- " + "\n- ".join(problems) +
                                 "\nFix them and send the final JSON again. Only cite evidence ids returned by tools."})
                continue
            result["problems"] = problems
            if ans is not None:
                result["answer"] = ans
                result["status"] = "ok"
            else:
                result["status"] = "invalid_answer"
            log(type="final", status=result["status"], answer=ans)
            break
        messages.append({"role": "user", "content": 'Unknown action. Use {"action":"tool",...} or {"action":"final",...}.'})
    result.update(tool_calls=n_tools, llm_calls=n_llm, repairs=repairs, tokens=usage,
                  llm_latency_s=round(llm_latency, 2), wall_s=round(time.time() - t_start, 2), trace_len=len(trace))
    return result, trace
