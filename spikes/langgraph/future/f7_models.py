# NOTE: the "ollama_chat/" row FAILS only because the fake server speaks OpenAI JSON, not Ollama /api/chat; that route is UNVERIFIED.
"""F7: model switch by config only, via langchain-litellm ChatLiteLLM -> a LOCAL fake OpenAI-compatible server (stands in for vLLM/Groq/Together/Ollama /v1).
No internet, no keys. Checks: config-only switching, bind_tools round trip, usage metadata, quirky open-weight outputs (malformed tool args, no tool_calls)."""
import json, threading, http.server, os, sys
os.environ["LITELLM_LOG"] = "ERROR"
PORT = 18765; MODE = {"m": "ok"}; SEEN = []
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); SEEN.append((self.path, body["model"], sorted(k for k in body if k not in ("messages",)), self.headers.get("Authorization")))
        args = {"ok": json.dumps({"ip": "1.2.3.4"}), "bad_json": '{"ip": "1.2.3.4"', "single_quote": "{'ip': '1.2.3.4'}"}.get(MODE["m"], "{}")
        msg = {"role": "assistant", "content": "I will call the tool" if MODE["m"] == "no_tool" else None}
        if MODE["m"] != "no_tool": msg["tool_calls"] = [{"id": "call_1", "type": "function", "function": {"name": "query_logs", "arguments": args}}]
        out = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": body["model"], "choices": [{"index": 0, "finish_reason": "tool_calls", "message": msg}],
                          "usage": {"prompt_tokens": 321, "completion_tokens": 12, "total_tokens": 333}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(out))); self.end_headers(); self.wfile.write(out)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

from langchain_litellm import ChatLiteLLM
from agent.tools import QueryLogsArgs
from langchain_core.tools import StructuredTool
tool = StructuredTool(name="query_logs", description="q", args_schema=QueryLogsArgs, func=lambda **k: "")
# A "config" is just data: the model string + optional endpoint/key/provider kwargs. Frontier + small + open-weight all go through the same constructor.
CONFIGS = {   # real names differ; api_base points at the fake server for the offline check
    "frontier (anthropic/claude-*, via openai-compat shim here)": dict(model="openai/claude-frontier", api_base=f"http://127.0.0.1:{PORT}/v1", api_key="k1"),
    "small (…/haiku-class)":                                      dict(model="openai/small-model",     api_base=f"http://127.0.0.1:{PORT}/v1", api_key="k2"),
    "open-weight llama via vLLM/Groq/Together (openai-compat)":    dict(model="openai/llama-3.1-8b-instruct", api_base=f"http://127.0.0.1:{PORT}/v1", api_key="k3"),
    "open-weight via Ollama native route":                         dict(model="ollama_chat/llama3.1", api_base=f"http://127.0.0.1:{PORT}"),
}
for name, cfg in CONFIGS.items():
    try:
        m = ChatLiteLLM(temperature=0, max_tokens=256, max_retries=0, request_timeout=10, **cfg).bind_tools([tool])
        ai = m.invoke("find 1.2.3.4")
        print(f"{name}: tool_calls={[(c['name'], c['args']) for c in ai.tool_calls]} usage={ai.usage_metadata and (ai.usage_metadata['input_tokens'], ai.usage_metadata['output_tokens'])} server_saw={SEEN[-1][:2]}")
    except Exception as e: print(f"{name}: FAILED {type(e).__name__}: {str(e)[:120]}")
print("request body keys sent (tools schema + params, same for every model):", SEEN[0][2])
m = ChatLiteLLM(model="openai/llama-3.1-8b-instruct", api_base=f"http://127.0.0.1:{PORT}/v1", api_key="k", max_retries=0).bind_tools([tool])
for mode in ["bad_json", "single_quote", "no_tool"]:
    MODE["m"] = mode; ai = m.invoke("x")
    print(f"quirk {mode}: tool_calls={ai.tool_calls} invalid_tool_calls={[(c['name'], c['args'], c.get('error')) for c in ai.invalid_tool_calls]} content={ai.content!r}")
srv.shutdown()
