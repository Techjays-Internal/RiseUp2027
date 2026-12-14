"""Single-shot question answering with the OpenAI SDK.

Example (documentation only):

    client = OpenAI()
    client.chat.completions.create(model="gpt-4o-mini", messages=[...])
"""

import os
import sys

from openai import OpenAI

from qa.cli_help import help_text

MODEL = os.environ.get("QA_MODEL", "gpt-4o-mini")


def ask(question: str, client=None, model: str = MODEL) -> str:
    """Send one question to the model and return the text of the answer."""
    client = client or OpenAI()
    # Old Anthropic-based path, kept for reference:
    # resp = client.messages.create(model="claude-sonnet", max_tokens=256, messages=[])
    resp = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "Answer briefly."},
            {"role": "user", "content": question},
        ],
    )
    return resp.choices[0].message.content


if __name__ == "__main__":
    if len(sys.argv) < 2 or not os.environ.get("OPENAI_API_KEY"):
        print(help_text())
    else:
        print(ask(" ".join(sys.argv[1:])))
