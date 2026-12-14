"""F5: guards in code via ADK callbacks: loop detection, cost cap, step cap w/ forced partial report,
<untrusted_log_data> wrapping, action policy. Per-run Guards instance (no globals). Run: ../.venv/bin/python f5_guards.py"""
import asyncio, json, pathlib, sys
from types import SimpleNamespace as NS
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.models import LlmResponse
from google.genai import types
from adk_sherlog import ScriptedLlm, investigate_async, trajectory
from agent.schemas import Period
from agent.store import LogStore, parse_time
from evals.fake_model import ScriptedModel

CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")
ALLOWLIST = {"10.0.0.1"}; PRICE_PER_TOKEN = 1e-4

class Guards:
    def __init__(self, max_cost=None, loop_n=3):
        self.max_cost, self.loop_n, self.cost, self.seen, self.stop = max_cost, loop_n, 0.0, {}, None
        self.violations = []
    # --- before_model: stop conditions; force a partial report (no tools but submit_report)
    def before_model(self, ctx, req):
        if self.stop:
            req.contents.append(types.Content(role="user", parts=[types.Part(text=f"Step limit reached ({self.stop}). Submit what you have now by calling submit_report.")]))
            req.config.tools = [t for t in (req.config.tools or [])]
            for t in req.config.tools:
                t.function_declarations = [d for d in (t.function_declarations or []) if d.name == "submit_report"]
            req.tools_dict = {k: v for k, v in req.tools_dict.items() if k == "submit_report"}
    # --- after_model: cost accounting from usage_metadata
    def after_model(self, ctx, resp):
        u = resp.usage_metadata
        if u: self.cost += (u.total_token_count or 0) * PRICE_PER_TOKEN
        if self.max_cost and self.cost >= self.max_cost and not self.stop: self.stop = "cost_cap"
    # --- before_tool: loop detection + action policy
    def before_tool(self, tool, args, ctx):
        if tool.name == "submit_report":
            bad = []
            for a in args.get("recommended_actions", []):
                if a["target"] in ALLOWLIST: bad.append(f"{a['target']} is allowlisted and must never be blocked")
                if a["ttl_hours"] > 24: bad.append("ttl_hours must be <= 24")
                if a["confidence"] < 0.8: bad.append("confidence must be >= 0.8")
            if bad:
                self.violations += bad; return {"error": "policy rejected: " + "; ".join(bad)}
            return None
        k = (tool.name, json.dumps(args, sort_keys=True)); self.seen[k] = self.seen.get(k, 0) + 1
        if self.seen[k] >= self.loop_n and not self.stop:
            self.stop = "loop_detected"
        if self.seen[k] > self.loop_n - 1:
            return {"error": "repeated identical call blocked", "hint": "use a different tool or submit"}
    # --- after_tool: untrusted-data wrapping
    def after_tool(self, tool, args, ctx, result):
        if tool.name == "submit_report": return None
        return {"untrusted": f"<untrusted_log_data>{json.dumps(result, default=str)}</untrusted_log_data>"}

class Looper:
    """Calls log_stats forever (same args) until told to submit."""
    def __call__(self, *, messages, **kw):
        return ScriptedModel()(messages=messages) if False else None

class LoopLlm(ScriptedLlm):
    """fake model: repeats log_stats; submits (with a bad action first, if bad=True) once told the limit was reached."""
    bad: bool = False
    async def generate_content_async(self, req, stream=False):
        text = " ".join(p.text or "" for c in req.contents for p in c.parts or [])
        rejected = any(p.function_response and p.function_response.name == "submit_report" and "policy rejected" in json.dumps(p.function_response.response)
                       for c in req.contents for p in c.parts or [])
        tool_names = [d.name for t in (req.config.tools or []) for d in (t.function_declarations or [])]
        body = {"verdict": "unclear", "summary": "partial", "recommended_actions": [] }
        if "Step limit reached" in text or self.bad:
            if self.bad and not rejected:
                body["recommended_actions"] = [{"type": "block_ip", "target": "10.0.0.1", "ttl_hours": 72, "confidence": 0.5}]
            fc = types.FunctionCall(id="s", name="submit_report", args=body)
        else: fc = types.FunctionCall(id=f"l{len(req.contents)}", name="log_stats", args={})
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=fc)]),
            usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=20, total_token_count=120))

async def run(name, model, guards, max_steps=20):
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    kw = dict(before_model_callback=guards.before_model, after_model_callback=guards.after_model,
              before_tool_callback=guards.before_tool, after_tool_callback=guards.after_tool)
    try:
        rep, ev = await investigate_async(period, store, model, max_steps=max_steps, agent_kw=kw)
        print(f"{name}: llm_calls={model.calls} stop={guards.stop} cost=${guards.cost:.4f} report={'yes, '+rep.summary if rep else None} incomplete={bool(guards.stop)} violations={guards.violations}")
        return ev
    except Exception as e:
        print(f"{name}: RAISED {type(e).__name__}: {str(e)[:120]} (llm_calls={model.calls})"); return []

async def main():
    # 1. loop detection (3x same tool+args) -> stop, forced partial report
    await run("loop-detect", LoopLlm(), Guards(loop_n=3))
    # 2. cost cap $0.0003 (=2.5 calls) -> stop, forced partial
    await run("cost-cap   ", LoopLlm(), Guards(max_cost=0.0003, loop_n=99))
    # 3. step cap only (ADK RunConfig.max_llm_calls=4), no guard -> what happens?
    await run("step-cap   ", LoopLlm(), Guards(loop_n=99), max_steps=4)
    # 4. policy rejection of disallowed action, then compliant resubmit
    await run("policy     ", LoopLlm(bad=True), Guards(loop_n=99), max_steps=6)
    # 5. normal case + wrapping evidence
    m = ScriptedLlm(); ev = await run("wrap       ", m, Guards())
    resp = [p.function_response.response for e in ev for p in (e.content.parts if e.content else []) if p.function_response and p.function_response.name == "log_stats"]
    print("   tool result seen by model starts with:", json.dumps(resp[0])[:80])
asyncio.run(main())
