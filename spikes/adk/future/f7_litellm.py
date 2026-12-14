"""F7: ADK LiteLlm wrapper end-to-end against a LOCAL fake OpenAI-compatible server (stands in for Ollama/vLLM/Groq/Together).
Model switch = config string only. Run: ../.venv/bin/python f7_litellm.py"""
import asyncio, json, os, pathlib, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"   # keep litellm from fetching its price map over the network
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.models.lite_llm import LiteLlm
from adk_sherlog import investigate_async, trajectory
from agent.schemas import Period
from agent.store import LogStore, parse_time
from evals.fake_model import ScriptedModel
CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")
REQS = []
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); REQS.append(body)
        msg = ScriptedModel()(messages=body["messages"]).choices[0].message
        m = {"role": "assistant", "content": msg.content or None}
        if msg.tool_calls: m["tool_calls"] = [{"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}} for c in msg.tool_calls]
        out = {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
               "choices": [{"index": 0, "message": m, "finish_reason": "tool_calls" if msg.tool_calls else "stop"}],
               "usage": {"prompt_tokens": 50, "completion_tokens": 10, "total_tokens": 60}}
        b = json.dumps(out).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}/v1"
async def main():
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    for name, model in [("frontier-style", "openai/gpt-frontier"), ("small", "openai/small-8b"), ("open-weight(vLLM/Ollama-style)", "openai/llama-3.1-70b-instruct")]:
        REQS.clear()
        rep, ev = await investigate_async(period, store, LiteLlm(model=model, api_base=base, api_key="none"))
        sent = REQS[0]
        print(f"{name:32s} model={model:32s} verdict={rep.verdict.value} traj={[n for n,_ in trajectory(ev)]} http_calls={len(REQS)}")
    print("tools sent on the wire:", [t["function"]["name"] for t in sent["tools"]], "| system msg first:", sent["messages"][0]["role"] == "system")
    t = [t for t in sent["tools"] if t["function"]["name"] == "query_logs"][0]["function"]["parameters"]
    print("query_logs schema keys on wire:", sorted(t["properties"])[:5], "... (our pydantic schema preserved:", "limit" in t["properties"], ")")
asyncio.run(main())
