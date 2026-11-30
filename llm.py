"""One place to build the chat model. Swap models (week 3) by changing .env only."""
import json
import os
import time

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler
from langchain_openai import ChatOpenAI

load_dotenv()
TRACE_FILE = os.path.join(os.path.dirname(__file__), "trace.log")


class Trace(BaseCallbackHandler):
    """Prints every model call and tool call with latency and tokens, and appends it to trace.log."""

    def __init__(self):
        self.start, self.done = {}, set()
        self.file = TRACE_FILE  # tests point this at their own per-run file
        self.tools_called: list[str] = []  # lets tests check the agent picked the right tool

    def _log(self, line: str):
        line = f"{time.strftime('%H:%M:%S')} {line}"
        print(line, flush=True)
        with open(self.file, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _ms(self, run_id) -> int:
        return int((time.time() - self.start.pop(run_id, time.time())) * 1000)

    def on_chat_model_start(self, serialized, messages, *, run_id, **kw):
        self.start.setdefault(run_id, time.time())

    def on_llm_end(self, response, *, run_id, **kw):
        if run_id in self.done:  # model-level and run-level handlers both fire; log once
            return
        self.done.add(run_id)
        msg = response.generations[0][0].message
        u = getattr(msg, "usage_metadata", None) or {}
        calls = [f"{c['name']}({json.dumps(c['args'])})" for c in getattr(msg, "tool_calls", [])]
        out = "calls " + ", ".join(calls) if calls else f"answers {str(msg.content)[:150]!r}"
        self._log(f"[model] {self._ms(run_id)}ms tokens in={u.get('input_tokens', '?')} "
                  f"out={u.get('output_tokens', '?')} -> {out}")

    def on_tool_start(self, serialized, input_str, *, run_id, **kw):
        self.start[run_id] = time.time()

    def on_tool_end(self, output, *, run_id, **kw):
        self.tools_called.append(kw.get("name", "tool"))
        result = str(getattr(output, "content", output)).replace("\n", " ")[:200]
        self._log(f"[tool]  {kw.get('name', 'tool')} {self._ms(run_id)}ms -> {result}")


TRACE = Trace()


def llm_settings(model: str | None = None) -> dict:
    """subAPI gateway by default. With ANTHROPIC_API_KEY (or OPENAI_API_KEY) set and no LLM_BASE_URL,
    call that provider directly through its OpenAI-compatible endpoint, so no gateway is needed."""
    if not os.getenv("LLM_BASE_URL") and os.getenv("ANTHROPIC_API_KEY"):
        return dict(base_url="https://api.anthropic.com/v1/", api_key=os.environ["ANTHROPIC_API_KEY"],
                    model=model or os.getenv("LLM_MODEL", "claude-haiku-5-5"))
    if not os.getenv("LLM_BASE_URL") and os.getenv("OPENAI_API_KEY"):
        return dict(base_url="https://api.openai.com/v1", api_key=os.environ["OPENAI_API_KEY"],
                    model=model or os.getenv("LLM_MODEL", "gpt-5-mini"))
    return dict(base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
                api_key=os.getenv("LLM_API_KEY", "local-dev"),
                model=model or os.getenv("LLM_MODEL", "claude/haiku"))


def get_llm(model: str | None = None) -> ChatOpenAI:
    return ChatOpenAI(
        **llm_settings(model),
        max_retries=0,   # subAPI: retries just burn subscription allowance
        timeout=150,
        callbacks=[TRACE],
    )
