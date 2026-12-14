"""Checks that .env exists, the API key works, and web search is reachable.

Run:  uv run python scripts/check_setup.py
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import anthropic

from research_agent.config import settings
from research_agent.tools import ToolContext, run_tool

ok = True

# 1. .env file and key present
if not Path(".env").exists():
    print("[FAIL] .env not found. Run:  copy .env.example .env   then paste your key into it.")
    sys.exit(1)
if not os.getenv("ANTHROPIC_API_KEY", "").startswith("sk-ant-"):
    print("[FAIL] ANTHROPIC_API_KEY in .env is missing or does not look like a key (sk-ant-...).")
    sys.exit(1)
print("[ OK ] .env found and ANTHROPIC_API_KEY is set")

# 2. Tiny API call to prove the key works
try:
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    resp = client.messages.create(
        model=settings.model,
        max_tokens=50,
        messages=[{"role": "user", "content": "Reply with just: ready"}],
    )
    reply = next((b.text for b in resp.content if b.type == "text"), "").strip()
    print(f"[ OK ] Anthropic API works with {settings.model} (reply: {reply!r}, "
          f"tokens in/out: {resp.usage.input_tokens}/{resp.usage.output_tokens})")
except anthropic.AuthenticationError:
    print("[FAIL] API key rejected - check the key in .env")
    ok = False
except anthropic.NotFoundError:
    print(f"[FAIL] Model '{settings.model}' not found - check ANTHROPIC_MODEL in .env")
    ok = False
except anthropic.APIConnectionError:
    print("[FAIL] Could not reach the Anthropic API - check your internet connection")
    ok = False

# 3. Web search reachable
result = run_tool("web_search", {"query": "python programming language", "max_results": 2}, ToolContext())
if result.get("results"):
    print(f"[ OK ] Web search works ({len(result['results'])} results)")
else:
    print(f"[FAIL] Web search returned nothing: {result}")
    ok = False

print("\nAll checks passed!" if ok else "\nSome checks failed - fix them before continuing.")
sys.exit(0 if ok else 1)
