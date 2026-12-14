"""A local stand-in for the gateway, so the loop can be tested without it.

The gateway is a shared subscription with two concurrent slots, and it is not
always up - it was down all of 2026-12-07 and 2026-12-08. That is a bad reason
to leave the loop's own behaviour untested, because the behaviour worth testing
here is not the model's judgement but the harness's: does the loop guard refuse
a repeat, does the step cap hold, does a tool error reach the model.

So: a scripted server. You hand it a list of assistant turns and it plays them
back in order, counting tokens honestly enough for the arithmetic to be checked.
It is not a model. It cannot tell you whether the agent is any good. It can tell
you whether the plumbing does what it claims.

    with stub([tool_call("solve", {...}), tool_call("solve", {...}), say("done")]) as url:
        os.environ["OPENAI_BASE_URL"] = url
"""
import contextlib
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


def tool_call(name, args, content=None):
    return {"content": content, "tool_calls": [
        {"id": f"call_{name}", "type": "function",
         "function": {"name": name, "arguments": json.dumps(args)}}]}


def say(text):
    return {"content": text, "tool_calls": None}


@contextlib.contextmanager
def stub(turns, prompt_tokens=1000, completion_tokens=50):
    """Serve `turns` in order on a free port. Yields the base_url."""
    state = {"i": 0, "seen": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            state["seen"].append(json.loads(body or "{}"))
            i = min(state["i"], len(turns) - 1)
            state["i"] += 1
            turn = turns[i]
            payload = {
                "id": "stub", "object": "chat.completion", "model": "claude",
                "choices": [{"index": 0, "finish_reason":
                             "tool_calls" if turn["tool_calls"] else "stop",
                             "message": {"role": "assistant", **turn}}],
                "usage": {"prompt_tokens": prompt_tokens,
                          "completion_tokens": completion_tokens,
                          "total_tokens": prompt_tokens + completion_tokens},
            }
            raw = json.dumps(payload).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    srv = HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield f"http://127.0.0.1:{srv.server_port}/v1", state
    finally:
        srv.shutdown()
        srv.server_close()
