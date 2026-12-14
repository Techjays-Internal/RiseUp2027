"""One live chat completion through the configured endpoint (subAPI by default).

Run: uv run python scripts/smoke.py
"""
from openai import OpenAI

from discovery.config import load_settings


def main() -> None:
    s = load_settings()
    client = OpenAI(base_url=s.openai_base_url, api_key=s.openai_api_key, max_retries=0, timeout=150)
    resp = client.chat.completions.create(
        model=s.model,
        messages=[{"role": "user", "content": "Reply with one short sentence confirming you are reachable."}],
    )
    print(f"endpoint={s.openai_base_url} model={s.model}")
    print("reply:", resp.choices[0].message.content)
    print("usage:", resp.usage)


if __name__ == "__main__":
    main()
