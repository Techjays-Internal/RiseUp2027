"""Spike (framework shortlist #2): the same restock agent on LangGraph's prebuilt ReAct agent.

Same ToolBox tools, same Pydantic argument models, same prompt, same golden cases and graders - only the loop
changes. Run from the repo root:
    spike/.venv-langgraph/bin/python spike/langgraph_spike.py G01 G03
    SPIKE_PROVIDER=openai-compat spike/.venv-langgraph/bin/python spike/langgraph_spike.py G01   # reproduces the 400
Needs LLM_API_KEY / LLM_BASE_URL / LLM_MODEL in .env (OpenAI-compatible endpoint).
"""

import asyncio
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from dotenv import load_dotenv  # noqa: E402
from langchain_core.tools import StructuredTool  # noqa: E402
from langchain_google_genai import ChatGoogleGenerativeAI  # noqa: E402
from langchain_openai import ChatOpenAI  # noqa: E402
from langgraph.prebuilt import create_react_agent  # noqa: E402

from app.core.prompts import SYSTEM_PROMPT, task_prompt  # noqa: E402
from app.core.tools import TOOL_ARGS  # noqa: E402
from evals.cases import build, grade, load_golden  # noqa: E402

load_dotenv(ROOT / ".env")
PROVIDER = os.environ.get("SPIKE_PROVIDER", "google-genai")  # google-genai | openai-compat


def lc_tools(box):
    tools = []
    for name, model in TOOL_ARGS.items():
        async def run(_name=name, **kwargs):
            return await box.call(_name, kwargs)
        tools.append(StructuredTool.from_function(coroutine=run, name=name, description=" ".join(model.__doc__.split()),
                                                  args_schema=model))
    return tools


async def run_case(case, golden):
    box, catalog = build(case, golden)
    box.trace.engine = "langgraph-spike"
    if PROVIDER == "openai-compat":  # Gemini via its OpenAI-compatible endpoint -> 400 on turn 2 (see DECISIONS.md)
        llm = ChatOpenAI(model=os.environ.get("LLM_MODEL", "gemini-3.8-flash"), base_url=os.environ["LLM_BASE_URL"],
                         api_key=os.environ["LLM_API_KEY"], max_retries=4)
    else:  # native Gemini integration keeps the thought signatures
        llm = ChatGoogleGenerativeAI(model=os.environ.get("LLM_MODEL", "gemini-3.8-flash"),
                                     google_api_key=os.environ["LLM_API_KEY"], max_retries=4)
    agent = create_react_agent(llm, lc_tools(box), prompt=SYSTEM_PROMPT)
    t = time.perf_counter()
    try:
        out = await agent.ainvoke({"messages": [("user", task_prompt(box.message))]}, {"recursion_limit": 40})
        msgs = out["messages"]
        tokens = sum((getattr(m, "usage_metadata", None) or {}).get("total_tokens", 0) for m in msgs)
        error = None
    except Exception as e:  # noqa: BLE001
        msgs, tokens, error = [], 0, f"{type(e).__name__}: {str(e)[:300]}"
    result = box.result() | {"stopped": {"reason": "finished" if box.finished else "not finished"},
                             "trace": box.trace.to_dict()}
    fails = ([error] if error else []) + grade(case, result, catalog)
    return case["id"], fails, len([m for m in msgs if m.type == "ai"]), tokens, round(time.perf_counter() - t, 1)


async def main(ids):
    golden = load_golden()
    for case in [c for c in golden["cases"] if not ids or c["id"] in ids]:
        cid, fails, ai_msgs, tokens, secs = await run_case(case, golden)
        print(f"{cid}  {'PASS' if not fails else 'FAIL'}  model turns={ai_msgs} tokens={tokens} {secs}s  {fails}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:]))
