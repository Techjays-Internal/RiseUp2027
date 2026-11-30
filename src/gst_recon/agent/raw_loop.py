"""A tool-calling agent loop written by hand, with no framework.

This exists to show what a framework does for us. The whole agent is:
    call the model -> if it asked for tools, run them and append the results -> repeat
until the model answers without asking for a tool, or we hit the step limit.
It speaks plain HTTP to any OpenAI-compatible /chat/completions endpoint (subAPI in dev).

Run:  python -m gst_recon.agent.raw_loop "Which invoices need follow-up?" --data out
"""

import argparse
import json
from pathlib import Path

import httpx

from gst_recon import config
from gst_recon.agent.toolkit import SYSTEM_PROMPT, Toolkit


def run(question: str, data_dir: Path, max_steps: int = config.MAX_STEPS) -> str:
    toolkit = Toolkit(data_dir, config.MATCH_TOLERANCE)
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}]
    model = config.model_for().split(":", 1)[-1]  # "openai:claude" -> "claude"
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY}"}

    with httpx.Client(base_url=config.LLM_BASE_URL, headers=headers, timeout=180) as client:
        for step in range(1, max_steps + 1):
            body = {"model": model, "messages": messages, "tools": toolkit.openai_schemas()}
            response = client.post("chat/completions", json=body)
            response.raise_for_status()
            message = response.json()["choices"][0]["message"]
            messages.append(message)  # the model's turn must stay in the history
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                return message.get("content") or ""
            for call in tool_calls:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    args = None
                result = toolkit.call(name, args) if args is not None else '{"error": "arguments were not valid JSON"}'
                print(f"[step {step}] tool {name}({args}) -> {len(result)} chars")
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    return f"Stopped after {max_steps} steps without a final answer."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Raw tool-calling loop (no framework)")
    parser.add_argument("question")
    parser.add_argument("--data", type=Path, default=Path("out"))
    args = parser.parse_args()
    config.require_llm_endpoint()
    print(run(args.question, args.data))
