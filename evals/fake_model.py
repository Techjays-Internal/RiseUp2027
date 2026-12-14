"""A scripted stand-in for an LLM, used to test the loop, tools, graders and runner offline.

It is NOT an agent and its scores mean nothing about Sherlog's quality: it follows a fixed policy
(log_stats -> match_signatures -> query_logs -> submit). Use --model fake in run_evals.py to
check the machinery; use a real model for real numbers.
"""
from __future__ import annotations

import json
from types import SimpleNamespace as NS

from agent.taxonomy import CLASSES
from agent.untrusted import unwrap

MIN_HITS_FOR_CAMPAIGN = 5


def _resp(tool: str | None, args: dict | None, call_id: str):
    calls = [NS(id=call_id, function=NS(name=tool, arguments=json.dumps(args or {})))] if tool else None
    msg = NS(content="" if tool else "no further action", tool_calls=calls)
    return NS(choices=[NS(message=msg, finish_reason="tool_calls" if tool else "stop")],
              usage=NS(prompt_tokens=0, completion_tokens=0))


def _tool_results(messages: list[dict]) -> dict[str, dict]:
    names = {c["id"]: c["function"]["name"] for m in messages if m["role"] == "assistant"
             for c in m.get("tool_calls", [])}
    return {names[m["tool_call_id"]]: json.loads(unwrap(m["content"])) for m in messages
            if m["role"] == "tool" and m["tool_call_id"] in names}


class ScriptedModel:
    def __call__(self, *, model=None, messages=None, tools=None, **kw):
        seen = _tool_results(messages)
        if "log_stats" not in seen:
            return _resp("log_stats", {}, "c1")
        stats = seen["log_stats"]
        if stats.get("total_requests", 0) == 0 or stats.get("total_requests") == stats.get("malformed_rows"):
            return _resp("submit_report", self._report("unclear", [], "No usable log data in this window."), "c9")
        if "match_signatures" not in seen:
            return _resp("match_signatures", {}, "c2")
        ms = seen["match_signatures"]
        ips = [r for r in ms["by_ip"] if r["matched"] >= MIN_HITS_FOR_CAMPAIGN]
        if not ips:
            return _resp("submit_report", self._report("benign", [], "No attack patterns found; traffic looks normal."), "c9")
        if "query_logs" not in seen:
            return _resp("query_logs", {"ip": ips[0]["ip"], "limit": 5}, "c3")
        campaigns, ev_all = [], []
        for row in ips:
            classes = sorted({ms["by_rule"][r]["class"] for r in row["rules"]})   # one IP can use several techniques
            ev = [s["request_id"] for s in ms["samples"] if s["ip"] == row["ip"]]
            if row["ip"] == ips[0]["ip"]:
                ev += [r["request_id"] for r in seen["query_logs"]["rows"][:3]]
            ev = sorted(set(ev))
            paths = sorted({s["path"] for s in ms["samples"] if s["ip"] == row["ip"]})[:3]
            campaigns.append({
                "source_ips": [row["ip"]], "target_paths": paths or ["/"],
                "first_seen": stats["time_range"][0], "last_seen": stats["time_range"][1],
                "request_count": row["matched"], "technique": " and ".join(f"{CLASSES[k]['capec']} {CLASSES[k]['name']}" for k in classes),
                "evidence": ev})
            ev_all += ev
        rep = self._report("attack", campaigns, f"{len(campaigns)} attack campaign(s) found.")
        rep["attack_types"] = sorted({c["technique"] for c in campaigns})
        rep["evidence"] = sorted(set(ev_all))
        rep["recommended_actions"] = [
            {"type": "block_ip", "target": c["source_ips"][0], "ttl_hours": 24, "confidence": 0.9,
             "rationale": c["technique"]} for c in campaigns]
        return _resp("submit_report", rep, "c9")

    @staticmethod
    def _report(verdict: str, campaigns: list, summary: str) -> dict:
        return {"verdict": verdict, "attack_types": [], "campaigns": campaigns, "evidence": [],
                "recommended_actions": [], "summary": summary}


def pai_function_model(policy: ScriptedModel | None = None):
    """The same scripted policy as a Pydantic AI FunctionModel, for offline engine tests."""
    from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
    from pydantic_ai.models.function import AgentInfo, FunctionModel

    policy = policy or ScriptedModel()

    def fn(messages, info: AgentInfo) -> ModelResponse:
        hist = []
        for m in messages:
            for p in m.parts:
                if isinstance(p, ToolCallPart):
                    hist.append({"role": "assistant", "tool_calls": [{"id": p.tool_call_id, "function": {
                        "name": p.tool_name, "arguments": p.args_as_json_str()}}]})
                elif isinstance(p, ToolReturnPart):
                    hist.append({"role": "tool", "tool_call_id": p.tool_call_id,
                                 "content": p.content if isinstance(p.content, str) else json.dumps(p.content, default=str)})
        c = policy(messages=hist).choices[0].message.tool_calls
        if not c:
            return ModelResponse(parts=[TextPart("done")])
        name = info.output_tools[0].name if c[0].function.name == "submit_report" else c[0].function.name
        return ModelResponse(parts=[ToolCallPart(name, json.loads(c[0].function.arguments), tool_call_id=c[0].id)])

    return FunctionModel(fn)
