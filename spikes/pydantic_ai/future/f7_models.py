"""F7: model swap by config string only. (1) construct frontier/small/open-weight models from 'provider:model' strings
with dummy keys. (2) end-to-end tool-calling against a local fake OpenAI-compatible server (stands in for Ollama/vLLM)
selected ONLY by env var + model string."""
import json, os, threading, http.server
from common import *
from pydantic import BaseModel
from pydantic_ai import Agent, Tool
from pydantic_ai.models import infer_model
from agent.tools import _clean

for k in ["ANTHROPIC_API_KEY","OPENAI_API_KEY","GROQ_API_KEY","TOGETHER_API_KEY","MISTRAL_API_KEY","GEMINI_API_KEY"]: os.environ[k] = "dummy"
os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:8765/v1"; os.environ["VLLM_BASE_URL"] = "http://127.0.0.1:8765/v1"
for s in ["anthropic:claude-opus-4-5", "anthropic:claude-haiku-4-5", "openai:gpt-4o-mini", "groq:llama-3.3-70b-versatile",
          "together:meta-llama/Llama-3.3-70B-Instruct-Turbo", "mistral:mistral-small-latest", "ollama:llama3.2", "vllm:google/gemma-3-27b-it", "google-cloud:gemini-3.1-flash"]:
    try:
        m = infer_model(s); print(f"{s:55s} -> {type(m).__name__} (system={m.system}, base_url={getattr(getattr(m, 'client', None), 'base_url', '-')})")
    except Exception as e: print(f"{s:55s} -> FAIL {type(e).__name__}: {str(e)[:80]}")

# (2) fake OpenAI-compatible server: first call -> tool_call log_stats, second -> final_result tool call
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        has_tool_result = any(m["role"] == "tool" for m in body["messages"])
        if not has_tool_result: tc = {"id": "c1", "type": "function", "function": {"name": "log_stats", "arguments": "{}"}}
        else: tc = {"id": "c2", "type": "function", "function": {"name": "final_result", "arguments": json.dumps({"summary": f"via {body['model']}"})}}
        resp = {"id": "x", "object": "chat.completion", "created": 0, "model": body["model"], "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {"role": "assistant", "content": None, "tool_calls": [tc]}}], "usage": {"prompt_tokens": 5, "completion_tokens": 5, "total_tokens": 10}}
        b = json.dumps(resp).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = http.server.HTTPServer(("127.0.0.1", 8765), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

class Out(BaseModel):
    summary: str
tb, _, _ = toolbox()
tools = [Tool.from_schema(function=(lambda _n=n, **kw: tb.call(_n, kw)), name=n, description=d, json_schema=_clean(m.model_json_schema())) for n, (d, m, _f) in tb.registry.items()]
for s in ["ollama:llama3.2", "vllm:google/gemma-3-27b-it"]:
    r = Agent(s, output_type=Out, tools=tools).run_sync("go", model_settings={"max_tokens": 512})
    print("E2E", s, "->", r.output, "| tools called:", [p.tool_name for m in r.all_messages() for p in m.parts if p.part_kind == "tool-call"])
