"""Confirms the model connection configured in .env works."""
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

missing = [k for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "OPENAI_MODEL") if not os.getenv(k)]
if missing:
    sys.exit(f"Missing in .env: {', '.join(missing)}")

client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL"), api_key=os.getenv("OPENAI_API_KEY"))
reply = client.chat.completions.create(
    model=os.getenv("OPENAI_MODEL"),
    messages=[{"role": "user", "content": "Reply with: connection ok"}],
)
print(reply.choices[0].message.content)
