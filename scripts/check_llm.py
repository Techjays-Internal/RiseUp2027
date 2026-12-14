"""Smoke test: one small LLM call through SubAPI, using only the settings in .env.

Usage:  python scripts/check_llm.py
Needs SubAPI running (cd ~/Developer/subAPI && npm start).
"""

import os
import time

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()

llm = ChatOpenAI(
    base_url=os.environ["LLM_BASE_URL"],
    api_key=os.environ["LLM_API_KEY"],
    model=os.environ["LLM_MODEL"],
    max_retries=0,  # SubAPI advice: don't hammer the gateway with retries
    timeout=150,
    use_responses_api=False,  # SubAPI only has Chat Completions
)

print(f"Calling {os.environ['LLM_MODEL']} at {os.environ['LLM_BASE_URL']} ...")
start = time.perf_counter()
reply = llm.invoke("In one short sentence, what does an OCR engine do?")
elapsed = time.perf_counter() - start

print("Reply:  ", reply.content)
print("Tokens: ", reply.usage_metadata)
print(f"Latency: {elapsed:.1f}s")
