"""Summarizer: one generate_content call, optional translation via the tool."""

import os

from google import genai

from summarizer.tools import translate

MODEL = os.environ.get("SUMMARIZER_MODEL", "gemini-2.0-flash")


class Summarizer:
    def __init__(self, client=None) -> None:
        self.client = client or genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))

    def summarize(self, text: str, max_sentences: int = 3) -> str:
        prompt = f"Summarize the following text in at most {max_sentences} sentences:\n\n{text}"
        response = self.client.models.generate_content(model=MODEL, contents=prompt)
        return response.text

    def summarize_in(self, text: str, language: str) -> str:
        return translate(self.summarize(text), language)


if __name__ == "__main__":
    sample = "Telltale watches agent endpoints. It records model calls and tool use. Teams review them later."
    print(Summarizer().summarize_in(sample, "French"))
