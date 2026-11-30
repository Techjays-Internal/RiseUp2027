"""LLM judge: a text model at temperature 0 that answers in strict JSON against a schema."""

import asyncio
import json
import logging

from google import genai
from google.genai import types

log = logging.getLogger("evals")

JUDGE_MODEL = "gemini-3.5-flash"


class JudgeError(RuntimeError):
    pass


class Judge:
    def __init__(self, api_key: str, model: str = JUDGE_MODEL):
        self.model = model
        self.client = genai.Client(api_key=api_key)

    async def ask(self, prompt: str, schema: dict, retries: int = 2) -> dict:
        config = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            response_schema=schema,
        )
        last: Exception | None = None
        for attempt in range(retries + 1):
            try:
                resp = await self.client.aio.models.generate_content(
                    model=self.model, contents=prompt, config=config
                )
                data = json.loads(resp.text or "")
                if not isinstance(data, dict):
                    raise JudgeError("the judge did not return a JSON object")
                missing = [k for k in schema.get("required", []) if k not in data]
                if missing:
                    raise JudgeError(f"the judge left out {missing}")
                return data
            except Exception as e:
                last = e
                log.info("judge attempt %d failed: %s", attempt + 1, type(e).__name__)
                await asyncio.sleep(2 * (attempt + 1))
        raise JudgeError(f"judge failed: {type(last).__name__}: {str(last)[:200]}")
