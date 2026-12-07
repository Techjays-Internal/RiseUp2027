"""Run the agent from a terminal (no browser) and print the step-by-step trace.

Examples (Windows, from the project folder):
  .venv\\Scripts\\python -m app.cli --user priya "Show all employees reporting to me."
  .venv\\Scripts\\python -m app.cli --user hr.admin --confirm yes "Change Meera's designation to Senior DevOps Engineer"
  .venv\\Scripts\\python -m app.cli --user arjun            (interactive chat; type 'exit' to quit)

--confirm decides what happens when the agent asks to save something:
  ask (default) = ask you y/n in the terminal, yes = auto-approve, no = auto-cancel.
Demo users: hr.admin, priya, suresh, arjun, divya, lakshmi (password Demo@123).
"""
import argparse
import json
import sys
import uuid

from langgraph.types import Command

from app.agent.graph import build_agent, run_config
from app.agent.llm import friendly_error
from app.agent.trace import format_trace, traced_invoke
from app.db.seed import ensure_seeded
from app.db.session import session_scope
from app.security.auth import authenticate


def _decide(pending: dict, mode: str) -> dict:
    print(f"\n⏸  CONFIRMATION NEEDED: {pending['title']}")
    print(json.dumps({k: v for k, v in pending.items() if k not in ("title",)}, indent=2, default=str))
    if mode == "ask":
        ok = input("Approve? [y/N] ").strip().lower() == "y"
    else:
        ok = mode == "yes"
        print(f"--confirm {mode}: {'approved' if ok else 'cancelled'}")
    resume = {"approved": ok}
    if pending["action"] == "assign_courses":
        resume["selected"] = [o["code"] for o in pending["options"]]
    return resume


def ask(agent, cfg, username: str, text: str, confirm: str, show_trace: bool = True) -> str:
    """One user message, including any confirm/resume rounds. Returns the final answer."""
    out, trace = traced_invoke(agent, {"messages": [("user", text)]}, cfg, username, text)
    if show_trace:
        print(format_trace(trace))
    while out.get("__interrupt__"):
        decision = _decide(out["__interrupt__"][0].value, confirm)
        out, trace = traced_invoke(agent, Command(resume=decision), cfg, username, f"[resume] {decision}")
        if show_trace:
            print(format_trace(trace))
    answer = out["messages"][-1].text
    print(f"\n🤖 {answer}\n")
    return answer


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="TechJays Training Agent (command line)")
    p.add_argument("--user", required=True, help="username, e.g. hr.admin, priya, arjun")
    p.add_argument("--password", default="Demo@123")
    p.add_argument("--confirm", choices=["ask", "yes", "no"], default="ask")
    p.add_argument("--no-trace", action="store_true", help="hide the step-by-step trace")
    p.add_argument("message", nargs="*", help="what to ask; leave empty for interactive chat")
    a = p.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # emojis on Windows terminals
    ensure_seeded()
    with session_scope() as s:
        user = authenticate(s, a.user, a.password)
    if not user:
        print("Login failed: wrong username or password.")
        return 1
    print(f"Logged in as {user.display_name} ({user.role.value})")

    agent, cfg = build_agent(user), run_config(uuid.uuid4().hex)
    if a.message:
        ask(agent, cfg, a.user, " ".join(a.message), a.confirm, not a.no_trace)
        return 0
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text.lower() in ("exit", "quit"):
            break
        if text:
            try:
                ask(agent, cfg, a.user, text, a.confirm, not a.no_trace)
            except Exception as e:  # still failing after the retries: explain, keep the chat alive
                print("\n⚠️  " + friendly_error(e) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
