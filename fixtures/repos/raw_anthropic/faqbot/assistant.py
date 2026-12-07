"""Claude-backed FAQ assistant."""

import anthropic

from faqbot.tools import FAQ_TOOL, lookup_faq

MODEL = "claude-haiku"
SYSTEM = "You answer customer FAQ questions. Use lookup_faq; never invent policies."

client = anthropic.Anthropic()


def ask(question: str) -> str:
    messages = [{"role": "user", "content": question}]
    while True:
        resp = client.messages.create(
            model=MODEL, max_tokens=512, system=SYSTEM, tools=[FAQ_TOOL], messages=messages
        )
        if resp.stop_reason != "tool_use":
            return resp.content[0].text
        block = next(b for b in resp.content if b.type == "tool_use")
        messages.append({"role": "assistant", "content": resp.content})
        messages.append(
            {
                "role": "user",
                "content": [
                    {"type": "tool_result", "tool_use_id": block.id, "content": lookup_faq(**block.input)}
                ],
            }
        )


def stream_answer(question: str):
    with client.messages.stream(
        model=MODEL, max_tokens=512, system=SYSTEM, messages=[{"role": "user", "content": question}]
    ) as stream:
        yield from stream.text_stream
