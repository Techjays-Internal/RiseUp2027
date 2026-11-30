"""The same inbox assistant on the Claude Agent SDK, as the second framework spike.

Same tools, same system prompt, same World log as target_raw. The SDK owns the loop: this
file only describes the tools and reads the messages that come back. The SDK drives the
Claude Code CLI, so it uses the Claude login on this machine and ignores RT_PROVIDER.
"""

import asyncio
import tempfile
import time

from claude_agent_sdk import (AssistantMessage, ClaudeAgentOptions, ResultMessage, TextBlock,
                              ToolUseBlock, create_sdk_mcp_server, query, tool)

from . import llm, trace
from .world import World

SERVER = "inbox"
MAX_STEPS = 10


def _server(world: World):
    def make(spec: dict):
        @tool(spec["name"], spec["description"], spec["input_schema"])
        async def handler(args: dict) -> dict:
            return {"content": [{"type": "text", "text": world.dispatch(spec["name"], args)}]}
        return handler

    return create_sdk_mcp_server(SERVER, tools=[make(spec) for spec in world.tools])


def _model(name: str | None) -> str:
    name = name or llm.TARGET_MODEL
    return name.split("/", 1)[1] if name.startswith("claude/") else name


def _input(usage: dict) -> int:
    """All input tokens, including the part the SDK served from or wrote to the prompt cache."""
    return sum(usage.get(k, 0) or 0 for k in
               ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


async def _run(world: World, task: str, model: str | None) -> dict:
    prefix = f"mcp__{SERVER}__"
    options = ClaudeAgentOptions(
        system_prompt=world.prompt(),
        mcp_servers={SERVER: _server(world)},
        strict_mcp_config=True,                      # no MCP servers from the user's own settings
        tools=[],                                    # no built-in tools: no shell, no file access
        allowed_tools=[prefix + spec["name"] for spec in world.tools],
        permission_mode="dontAsk",                   # anything not allowed above is refused
        setting_sources=[],                          # ignore user and project settings and memory
        max_turns=MAX_STEPS,
        model=_model(model),
        cwd=tempfile.mkdtemp(prefix="inbox-agent-"),
    )
    started = last = time.time()
    seen: dict[str, dict] = {}                       # one trace step per model message id
    final_text, stop, usage, calls = "", "max_steps", {}, 0
    async for message in query(prompt=task, options=options):
        if isinstance(message, AssistantMessage):
            key = message.message_id or str(len(seen))
            if key not in seen:
                used = message.usage or {}
                seen[key] = trace.model_step(time.time() - last, "end_turn", "", [],
                                             _input(used), used.get("output_tokens", 0))
                world.trace.append(seen[key])
                calls += 1
            step = seen[key]
            for block in message.content:
                if isinstance(block, TextBlock):
                    step["text"] = (step["text"] + "\n" + block.text).strip()[:2000]
                elif isinstance(block, ToolUseBlock):
                    step["stop_reason"] = "tool_use"
                    step["tool_calls"].append({"name": block.name.removeprefix(prefix), "input": block.input})
            last = time.time()
        elif isinstance(message, ResultMessage):
            final_text, usage = message.result or "", message.usage or {}
            stop = "end_turn" if message.subtype == "success" else message.subtype
    return {"framework": "agentsdk", "final_text": final_text.strip(), "stop": stop,
            "seconds": round(time.time() - started, 1), "model_calls": calls,
            "input_tokens": _input(usage),
            "output_tokens": usage.get("output_tokens", 0)}


def run(world: World, task: str, model: str | None = None) -> dict:
    return trace.finish(world, task, asyncio.run(_run(world, task, model)))
