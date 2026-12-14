"""ChatService: holds the client from the factory and answers user messages."""

import json
import os

from chatsvc.providers import get_client
from chatsvc.tools import TOOLS, summarize_thread

MODEL = os.environ.get("CHAT_MODEL", "gpt-4o-mini")


class ChatService:
    def __init__(self, provider: str = "openai") -> None:
        self._client = get_client(provider)
        self.threads: dict[str, list[dict]] = {}

    def reply(self, thread_id: str, text: str) -> str:
        history = self.threads.setdefault(thread_id, [])
        history.append({"role": "user", "content": text})
        convo = list(history)
        content = ""
        for _ in range(3):
            resp = self._client.chat.completions.create(model=MODEL, messages=convo, tools=TOOLS)
            msg = resp.choices[0].message
            if not msg.tool_calls:
                content = msg.content
                break
            convo.append({"role": "assistant", "tool_calls": msg.tool_calls})
            for call in msg.tool_calls:
                args = json.loads(call.function.arguments or "{}")
                result = summarize_thread(history, **args)
                convo.append({"role": "tool", "tool_call_id": call.id, "content": result})
        history.append({"role": "assistant", "content": content})
        return content


if __name__ == "__main__":
    svc = ChatService()
    print(svc.reply("demo", "Hello! Please summarise our chat so far."))
