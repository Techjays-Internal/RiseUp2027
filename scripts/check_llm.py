"""Checks that the configured model backend answers, including a tool call.

    python scripts/check_llm.py

Reads .env, sends one plain request and one request that should produce a tool
call, and prints what came back. Exits non-zero on failure. Uses a small amount
of allowance (SubAPI) or credit (Gemini).
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

from incident_agent.llm import ConfigError, load_config, make_client  # noqa: E402

TOOL = {
    'type': 'function',
    'function': {
        'name': 'get_service_status',
        'description': 'Returns the status of a production service.',
        'parameters': {
            'type': 'object',
            'properties': {'service': {'type': 'string', 'description': 'Service name'}},
            'required': ['service'],
        },
    },
}


def main() -> int:
    load_dotenv()
    try:
        config = load_config()
    except ConfigError as exc:
        print(f'Config error: {exc}')
        return 2
    print(f'Backend: {config.backend}  model: {config.model}  url: {config.base_url}')
    client = make_client(config)

    try:
        started = time.monotonic()
        reply = client.chat.completions.create(
            model=config.model,
            messages=[{'role': 'user', 'content': 'Reply with exactly: OK'}],
        )
        print(f'1. Plain call: {reply.choices[0].message.content!r} '
              f'({time.monotonic() - started:.1f}s)')

        started = time.monotonic()
        reply = client.chat.completions.create(
            model=config.model,
            messages=[{'role': 'user', 'content': 'Check the status of the service "hirefinch-app".'}],
            tools=[TOOL],
            tool_choice='required',
        )
        calls = reply.choices[0].message.tool_calls or []
        if not calls:
            print('2. Tool call: FAILED, the model answered without calling the tool')
            return 1
        call = calls[0]
        print(f'2. Tool call: {call.function.name}({json.loads(call.function.arguments)}) '
              f'({time.monotonic() - started:.1f}s)')
    except Exception as exc:  # connection refused, auth error, 4xx/5xx
        print(f'Request failed: {type(exc).__name__}: {exc}')
        if config.backend == 'subapi':
            print('Is SubAPI running? Start it with `npm start` in the subAPI repo.')
        return 1

    print('OK: the backend works, including tool calls.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
