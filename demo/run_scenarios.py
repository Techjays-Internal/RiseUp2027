r"""Run the 3 Week-1 demo scenarios against the REAL LLM, printing every step.
Uses a throw-away database so the demo data is not changed. Every run is traced
(printed + saved in traces/).
Run:  .venv\Scripts\python demo\run_scenarios.py
"""
import os
import sys
import tempfile
import time
import uuid
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # emojis on Windows terminals
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/scenario.db".replace("\\", "/")

from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402
from langgraph.types import Command  # noqa: E402

from app.agent.graph import build_agent, run_config  # noqa: E402
from app.agent.trace import format_trace, traced_invoke  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db.seed import ensure_seeded  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.security.auth import authenticate  # noqa: E402

ensure_seeded()
print(f"Model: {get_settings().llm_provider} / {get_settings().llm_model}")


def show_new(messages, seen):
    for m in messages[seen:]:
        if isinstance(m, AIMessage):
            for tc in m.tool_calls:
                print(f"   🔧 AI calls tool: {tc['name']}({tc['args']})")
            if m.text:
                print(f"   🤖 AI: {m.text}")
        elif isinstance(m, ToolMessage):
            print(f"   📦 tool result: {m.content[:160]}{'…' if len(m.content) > 160 else ''}")
    return len(messages)


def chat(agent, cfg, text, seen, auto_select=None, username="?"):
    print(f"\n👤 USER: {text}")
    t = time.time()
    out, tr = traced_invoke(agent, {"messages": [("user", text)]}, cfg, username, text)
    print(format_trace(tr))
    seen = show_new(out["messages"], seen)
    while "__interrupt__" in out:
        p = out["__interrupt__"][0].value
        if p["action"] == "assign_courses":
            codes = [o["code"] for o in p["options"]]
            sel = [c for c in codes if c not in (auto_select or [])]
            print(f"   ⏸️ CONFIRM? {p['title']} options={codes} -> user keeps {sel}")
            resume = {"approved": True, "selected": sel}
        else:
            print(f"   ⏸️ CONFIRM? {p['title']} {p['details']} -> user clicks Confirm")
            resume = {"approved": True}
        out, tr = traced_invoke(agent, Command(resume=resume), cfg, username, f"[resume] {resume}")
        print(format_trace(tr))
        seen = show_new(out["messages"], seen)
    print(f"   ⏱️ {time.time() - t:.1f}s")
    return seen


def scenario(title, username, prompts, untick=None):
    print("\n" + "=" * 70 + f"\n{title}  (logged in as {username})\n" + "=" * 70)
    with session_scope() as s:
        user = authenticate(s, username, "Demo@123")
    agent, cfg, seen = build_agent(user), run_config(uuid.uuid4().hex), 0
    for p in prompts:
        seen = chat(agent, cfg, p, seen, untick, username)


scenario("SCENARIO 1 - HR/Admin", "hr.admin", [
    "Add a new employee named Raj Kumar. He is joining as a Java Developer in the Engineering department. His manager is Priya.",
], untick=["K8S301"])
scenario("SCENARIO 2 - Manager", "priya", [
    "Show all employees reporting to me.",
    "Assign Spring Boot and SQL training to Arjun.",
    "Show me Lakshmi's training status.",
])
scenario("SCENARIO 3 - Employee", "arjun", [
    "Show my pending mandatory courses.",
    "Which courses are overdue?",
    "Show me Divya's completed courses.",
])
