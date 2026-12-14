"""Translate tool: a second generate_content call with its own prompt."""

import os

from google import genai

MODEL = os.environ.get("SUMMARIZER_MODEL", "gemini-2.0-flash")


def _client():
    return genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))


def translate(text: str, language: str) -> str:
    """Translate text into the given language."""
    prompt = f"Translate the following text into {language}. Reply with the translation only:\n\n{text}"
    response = _client().models.generate_content(model=MODEL, contents=prompt)
    return response.text


TOOLS = [translate]
