r"""Check the Wednesday harness against the REAL model (Week 2, Wednesday):

1. prompt caching works (cached tokens show up from the 2nd model call on);
2. long chats: old tool results are cleared server-side (the clearing threshold is
   lowered to 6,000 tokens here so it happens within a few questions);
3. the chat survives a "restart": halfway through, the agent and its database
   connection are thrown away and rebuilt from data on disk;
4. the history stays append-only. This runs with STRICT preserved-thinking checks
   (`prefix_mismatch_behavior: "error"`), so if saving/reloading, the date note or
   the clearing ever changed an earlier message, the API would answer with a 400.

Run (Windows, from the project folder; costs about $0.25):
  .venv\Scripts\python -m demo.check_context
"""
import os
import sqlite3
import sys
import tempfile
import uuid

QUESTIONS = ["Show my team.", "What is Arjun's training status?", "And Divya's?",
             "And Karthik's?", "And Meera's?", "Which of these people has the most overdue courses?"]
RESTART_AFTER = 3


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    tmp = tempfile.mkdtemp()
    os.environ["DATABASE_URL"] = f"sqlite:///{tmp}/ctx.db".replace("\\", "/")
    from langgraph.checkpoint.sqlite import SqliteSaver

    from app.agent.graph import build_agent, run_config
    from app.agent.llm import get_chat_model
    from app.agent.trace import format_trace, traced_invoke
    from app.config import get_settings
    from app.db.seed import ensure_seeded
    from app.db.session import session_scope
    from app.security.auth import authenticate
    ensure_seeded()
    with session_scope() as s:
        user = authenticate(s, "priya", "Demo@123")

    settings = get_settings().model_copy(update={"context_trigger_tokens": 6000, "context_keep_tool_uses": 1,
                                                      "context_clear_at_least": 300})
    base = get_chat_model(settings)
    strict = base.model_copy(update={
        "thinking": {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "error"}},
        "betas": [*base.betas, "thinking-binding-controls-2026-08-01"],
    })
    cp_file, cfg = f"{tmp}/checkpoints.db", run_config(uuid.uuid4().hex)

    def fresh_agent():
        return build_agent(user, llm=strict, checkpointer=SqliteSaver(sqlite3.connect(cp_file, check_same_thread=False)))

    agent, totals = fresh_agent(), {"cost": 0.0, "cached": 0, "input": 0, "cleared": 0}
    for i, q in enumerate(QUESTIONS, 1):
        if i == RESTART_AFTER + 1:
            agent = fresh_agent()
            print("\n" + "#" * 70 + "\n# RESTART: new agent + new database connection, chat loaded from disk\n" + "#" * 70)
        out, t = traced_invoke(agent, {"messages": [("user", q)]}, cfg, "priya", f"[context {i}] {q}")
        print(f"\n--- Q{i}: {q}")
        print(format_trace(t))
        for st in t["steps"]:
            if st["type"] == "model_call":
                totals["cached"] += st.get("cache_read_tokens", 0)
                totals["input"] += st["input_tokens"]
                totals["cleared"] += bool(st.get("context_cleared"))
        totals["cost"] += t["totals"]["cost_usd"]
        print(f"🤖 {out['messages'][-1].text[:200]}")

    n = len(agent.get_state(cfg).values["messages"])
    print(f"\nSUMMARY: {len(QUESTIONS)} questions, {n} messages kept in the saved chat, "
          f"{totals['cached']:,}/{totals['input']:,} input tokens read from cache "
          f"({totals['cached'] / max(totals['input'], 1):.0%}), old tool results cleared server-side on {totals['cleared']} model calls, ${totals['cost']:.4f} total. No 400 = history stayed append-only.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
