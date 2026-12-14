"""Bedrock Converse chat loop with one tool."""

import os

import boto3

from bedrock_agent.tools import TOOL_FUNCS, TOOL_SPEC

MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "anthropic.claude-3-5-haiku-20241022-v1:0")


class BedrockChat:
    def __init__(self, client=None) -> None:
        self.client = client or boto3.client("bedrock-runtime")

    def ask(self, messages: list[dict]) -> dict:
        return self.client.converse(
            modelId=MODEL_ID,
            messages=messages,
            system=[{"text": "You write short reports and store them with upload_report."}],
            toolConfig={"tools": [TOOL_SPEC]},
        )

    def run(self, prompt: str, max_turns: int = 4) -> str:
        messages = [{"role": "user", "content": [{"text": prompt}]}]
        for _ in range(max_turns):
            reply = self.ask(messages)
            message = reply["output"]["message"]
            messages.append(message)
            uses = [c["toolUse"] for c in message["content"] if "toolUse" in c]
            if not uses:
                return "".join(c.get("text", "") for c in message["content"])
            results = []
            for use in uses:
                out = TOOL_FUNCS[use["name"]](**use["input"])
                results.append({"toolResult": {"toolUseId": use["toolUseId"], "content": [{"json": out}]}})
            messages.append({"role": "user", "content": results})
        return "turn limit"


if __name__ == "__main__":
    print(BedrockChat().run("Write a one-line status report and upload it as status.txt"))
