"""Adapted from the openai-python README quickstart (Apache-2.0); see README.md."""

import os

from openai import OpenAI

MODEL = os.environ.get("QUICKSTART_MODEL", "gpt-4o")

client = OpenAI(
    # This is the default and can be omitted
    api_key=os.environ.get("OPENAI_API_KEY"),
)


def pirate_respond(question: str) -> str:
    response = client.responses.create(
        model=MODEL,
        instructions="You are a coding assistant that talks like a pirate.",
        input=question,
    )
    return response.output_text


def pirate_chat(question: str) -> str:
    completion = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "developer", "content": "Talk like a pirate."},
            {"role": "user", "content": question},
        ],
    )
    return completion.choices[0].message.content
