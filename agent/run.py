"""Run the infra agent once from the terminal, printing each tool call as it happens.

    .venv/bin/python run.py --repo ~/Downloads/bos-irona-main --app irona --env dev
"""

import argparse
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / "infra_agent" / ".env")

from google.adk.runners import InMemoryRunner  # noqa: E402
from google.genai import types  # noqa: E402

from infra_agent.agent import root_agent  # noqa: E402


async def main(repo: str, app: str, env: str, prompt_file: str | None = None) -> None:
    runner = InMemoryRunner(agent=root_agent, app_name="infra_agent")
    session = await runner.session_service.create_session(app_name="infra_agent", user_id=os.environ.get("USER", "dev"))
    if prompt_file:
        # The prompt is a committed file, so the result can be traced to exactly what was asked.
        prompt = Path(prompt_file).read_text().replace("~/", str(Path.home()) + "/")
    else:
        prompt = f"Repo: {Path(repo).expanduser().resolve()}\nApp: {app}\nEnvironment: {env}\nProduce the environment and its review."
    print(f"--- prompt ---\n{prompt}\n--------------")
    msg = types.Content(role="user", parts=[types.Part(text=prompt)])
    final = ""
    async for event in runner.run_async(user_id=session.user_id, session_id=session.id, new_message=msg):
        for part in (event.content.parts if event.content and event.content.parts else []):
            if part.function_call:
                args = {k: (v if not isinstance(v, str) or len(v) < 80 else v[:80] + "…") for k, v in (part.function_call.args or {}).items()}
                print(f"→ {part.function_call.name}({args})")
            elif part.function_response:
                r = part.function_response.response or {}
                flag = "error" if "error" in r or r.get("ok") is False or r.get("passed") is False else "ok"
                print(f"  ← {part.function_response.name}: {flag}")
            elif part.text and event.is_final_response():
                final = part.text
    print("\n" + final)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--prompt-file", help="Use this committed prompt instead of --repo/--app/--env.")
    p.add_argument("--repo")
    p.add_argument("--app")
    p.add_argument("--env", default="dev")
    a = p.parse_args()
    if not a.prompt_file and not (a.repo and a.app):
        p.error("give --prompt-file, or --repo and --app")
    asyncio.run(main(a.repo, a.app, a.env, a.prompt_file))
