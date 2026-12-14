r"""Break the harness on purpose and watch how the REAL model copes (Week 2, Tuesday:
"test by hand: kill a tool, return malformed data, return an empty result").

Each scenario switches on one fault, asks a normal question and prints what the
user sees plus the step-by-step trace. Runs on a throw-away copy of the demo
database, so data/training.db is never touched.

Run (Windows, from the project folder; needs ANTHROPIC_API_KEY in .env, costs ~$0.15):
  .venv\Scripts\python -m demo.break_the_tools
  .venv\Scripts\python -m demo.break_the_tools --only timeout
"""
import argparse
import os
import sys
import tempfile
import uuid

SCENARIOS = [
    # (key, what we break, user, question, fault on which tool)
    ("kill", "Kill a tool: get_my_team crashes", "priya", "Show my team.", ("get_my_team", "crash")),
    ("malformed", "Malformed data: get_training_status returns half a JSON document", "arjun",
     "Which of my courses are overdue?", ("get_training_status", "malformed")),
    ("empty", "Empty result: search_employees returns nothing at all", "hr.admin",
     "Show all employees in the QA department.", ("search_employees", "empty")),
    ("timeout", "Model too slow: 0.01 s time limit, 1 retry", "priya", "Show my team.", None),
]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Break the tools on purpose")
    p.add_argument("--only", choices=[s[0] for s in SCENARIOS])
    a = p.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/break.db".replace("\\", "/")
    from app.agent import tools as tools_mod
    from app.agent.graph import build_agent, run_config
    from app.agent.llm import friendly_error, get_chat_model
    from app.agent.trace import format_trace, traced_invoke
    from app.config import get_settings
    from app.db.seed import ensure_seeded
    from app.db.session import session_scope
    from app.security.auth import authenticate
    ensure_seeded()

    for key, title, username, question, fault in SCENARIOS:
        if a.only and key != a.only:
            continue
        print("=" * 78 + f"\n{title}\n{username}: {question}\n" + "-" * 78)
        with session_scope() as s:
            user = authenticate(s, username, "Demo@123")
        tools_mod.FAULTS.clear()
        llm = None
        if fault:
            tools_mod.FAULTS[fault[0]] = fault[1]
        else:
            llm = get_chat_model(get_settings().model_copy(update={"llm_timeout_s": 0.01, "llm_max_retries": 1}))
        agent = build_agent(user, llm=llm)
        try:
            out, trace = traced_invoke(agent, {"messages": [("user", question)]}, run_config(uuid.uuid4().hex),
                                       username, f"[break:{key}] {question}")
            print(format_trace(trace))
            print(f"\nUser sees:\n{out['messages'][-1].text}\n")
        except Exception as e:
            print(f"Run stopped: {type(e).__name__}\n\nUser sees:\n⚠️  {friendly_error(e)}\n")
        finally:
            tools_mod.FAULTS.clear()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
