"""F1: propose_block pauses for a human; state serialised to disk; resumed in a NEW process.
usage: f1_approval.py start | f1_approval.py resume approve|deny | f1_approval.py eval"""
import json, pathlib, sys
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, ApprovalRequired, DeferredToolRequests, DeferredToolResults, ToolDenied, RunContext
from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai.models.function import FunctionModel, AgentInfo

STATE = pathlib.Path(__file__).parent / "f1_state.json"
APPLIED = pathlib.Path(__file__).parent / "f1_applied.json"   # stand-in for the WAF: written only when a block is APPLIED

class Done(BaseModel):
    summary: str

def policy(messages, info: AgentInfo):
    n = len(returned(messages))
    if n == 0 and not any(getattr(p, "part_kind", "") == "tool-call" for m in messages for p in m.parts):
        return call("propose_block", {"ip": "1.2.3.4", "ttl_hours": 4, "confidence": 0.93}, 1)
    last = returned(messages)[-1].content
    return call(info.output_tools[0].name, {"summary": f"block result: {last}"}, 9)

def make_agent(auto_deny=False):
    agent = Agent(FunctionModel(policy), output_type=[Done, DeferredToolRequests])
    @agent.tool
    def propose_block(ctx: RunContext, ip: str, ttl_hours: int, confidence: float) -> str:
        if not ctx.tool_call_approved:
            if auto_deny:   # eval mode: never ask a human
                return "AUTO-DENIED (eval run); recorded, not applied"
            raise ApprovalRequired(metadata={"ip": ip, "ttl": ttl_hours})
        APPLIED.write_text(json.dumps({"applied": ip}))   # remediation only reachable after approval
        return f"applied block {ip}"
    return agent

if __name__ == "__main__":
    mode = sys.argv[1]
    APPLIED.unlink(missing_ok=True) if mode == "start" else None
    if mode == "start":
        r = make_agent().run_sync("investigate")
        assert isinstance(r.output, DeferredToolRequests), r.output
        print("PAUSED approvals:", [(c.tool_name, c.args) for c in r.output.approvals], "metadata:", r.output.metadata)
        STATE.write_text(json.dumps({"messages": ModelMessagesTypeAdapter.dump_python(r.all_messages(), mode="json"),
                                     "approval_ids": [c.tool_call_id for c in r.output.approvals]}))
        print("state written:", STATE.name, "| applied file exists:", APPLIED.exists())
    elif mode == "resume":
        decision = sys.argv[2]
        s = json.loads(STATE.read_text())
        hist = ModelMessagesTypeAdapter.validate_python(s["messages"])
        res = DeferredToolResults()
        for cid in s["approval_ids"]:
            res.approvals[cid] = True if decision == "approve" else ToolDenied("human denied the block")
        r = make_agent().run_sync(message_history=hist, deferred_tool_results=res)
        print("RESUMED in pid-fresh process ->", r.output, "| applied file exists:", APPLIED.exists())
    elif mode == "eval":
        r = make_agent(auto_deny=True).run_sync("investigate")
        print("EVAL ->", r.output, "| applied file exists:", APPLIED.exists())
