"""One-shot summariser."""

from openai import OpenAI

from summarizer.config import MODEL, OPENAI_API_KEY

INSTRUCTIONS = "Summarise the document in three bullet points."


def summarize(text: str, client: OpenAI | None = None) -> str:
    client = client or OpenAI(api_key=OPENAI_API_KEY)
    resp = client.responses.create(model=MODEL, instructions=INSTRUCTIONS, input=text)
    return resp.output_text
