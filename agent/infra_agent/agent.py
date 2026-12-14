"""Infra agent: reads an app repo and our module library, writes the environment's
Terraform, checks it, and hands a person a review. It never applies anything."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from google.adk.agents import Agent
from google.adk.models.google_llm import Gemini
from google.genai import types

from . import tools

MODEL = os.environ.get("INFRA_AGENT_MODEL", "gemini-pro-latest")
MAX_TOOL_CALLS = int(os.environ.get("INFRA_AGENT_MAX_TOOL_CALLS", "80"))
AUDIT_DIR = Path(__file__).resolve().parents[1] / "runs"

SKILLS_DIR = Path(__file__).resolve().parents[1] / "skills"


def load_skills() -> str:
    """The skill pack: every Markdown file under agent/skills/, in name order (README excluded)."""
    files = sorted(p for p in SKILLS_DIR.rglob("*.md") if p.name != "README.md")
    return "\n\n".join(f"<!-- {p.relative_to(SKILLS_DIR)} -->\n{p.read_text()}" for p in files)


INSTRUCTION = load_skills()


def _guard(tool, args, tool_context):
    """Log every tool call and stop runaway loops. Returning a dict skips the tool."""
    count = tool_context.state.get("tool_calls", 0) + 1
    tool_context.state["tool_calls"] = count
    AUDIT_DIR.mkdir(exist_ok=True)
    safe_args = {k: (v if not isinstance(v, str) or len(v) < 300 else v[:300] + "…") for k, v in args.items()}
    with open(AUDIT_DIR / "audit.jsonl", "a") as f:
        f.write(json.dumps({"ts": time.time(), "call": count, "tool": tool.name, "args": safe_args}) + "\n")
    if count > MAX_TOOL_CALLS:
        return {"error": f"Tool budget of {MAX_TOOL_CALLS} calls used up. Stop and report where you are."}
    return None


root_agent = Agent(
    name="infra_agent",
    # Gemini answers 429/503 under load; back off for up to ~3 minutes instead of dying mid-run.
    model=Gemini(
        model=MODEL,
        retry_options=types.HttpRetryOptions(
            attempts=8, initial_delay=2, max_delay=60, exp_base=2, http_status_codes=[429, 500, 503, 504]
        ),
    ),
    description="Turns an application repo into reviewed, validated Terraform for one environment.",
    instruction=INSTRUCTION,
    tools=[
        tools.scan_repo,
        tools.read_repo_file,
        tools.list_repo_dir,
        tools.search_repo,
        tools.read_compose,
        tools.list_modules,
        tools.read_module,
        tools.write_profile,
        tools.write_env_file,
        tools.read_env_files,
        tools.terraform_validate,
        tools.policy_check,
        tools.terraform_plan,
    ],
    before_tool_callback=_guard,
    generate_content_config=types.GenerateContentConfig(temperature=0.2),
)
