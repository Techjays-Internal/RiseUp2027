"""The hand-written agent loop, with no framework (week 1, before choosing Pipecat).

    python -m raw_loop.raw_loop --caller 9847000231 "ബില്ല് ഇത്ര കൂടുതൽ എന്താ? കൺസ്യൂമർ നമ്പർ 1004500231"

One caller message in, then: model call -> tool call -> tool result -> repeat until the
model answers without calling a tool, or MAX_STEPS is reached. Talks to the Gemini Live
API directly with the google-genai SDK, uses two real tools over the KPU database, and
prints a step-by-step trace with tokens and latency. Kept as the baseline that shows what
the framework and the harness add; see DECISIONS.md (D11).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

from domains.electricity.seed import build
from voicedesk.config import ROOT

load_dotenv(ROOT / ".env")
MAX_STEPS = 6
DB = ROOT / "domains" / "electricity" / "data" / "electricity.db"


def db() -> sqlite3.Connection:
    if not DB.exists():
        build(DB)
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


# Tool 1 and 2. By hand: no schema validation, no verification gate, no confirmation.
def verify_caller(caller_number: str, consumer_number: str) -> dict:
    row = db().execute("SELECT consumer_id, area, status FROM consumers WHERE consumer_id = ? AND phone = ?",
                       (consumer_number, caller_number)).fetchone()
    return {"verified": True, **dict(row)} if row else {"verified": False}


def get_bills(consumer_number: str, months: int = 3) -> dict:
    rows = db().execute("SELECT bill_month, units, reading_type, arrears, late_fee, total FROM bills "
                        "WHERE consumer_id = ? ORDER BY bill_month DESC LIMIT ?", (consumer_number, months))
    return {"bills": [dict(r) for r in rows]}


# Tool schemas, also by hand.
TOOLS = [types.Tool(function_declarations=[
    types.FunctionDeclaration(
        name="verify_caller", description="Check the consumer number belongs to the calling phone.",
        parameters=types.Schema(type="OBJECT", properties={
            "consumer_number": types.Schema(type="STRING")}, required=["consumer_number"])),
    types.FunctionDeclaration(
        name="get_bills", description="Recent bills for a verified consumer, newest first.",
        parameters=types.Schema(type="OBJECT", properties={
            "consumer_number": types.Schema(type="STRING"), "months": types.Schema(type="INTEGER")},
            required=["consumer_number"])),
])]

SYSTEM = ("You are the phone helpline agent of Kerala Power Utility (fictional). Reply briefly in the caller's "
          "language. Verify the caller with verify_caller before get_bills. Explain why the bill is high "
          "from the data only.")


async def run(caller: str, message: str) -> None:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"],
                          http_options={"api_version": os.getenv("GEMINI_API_VERSION", "v1beta")})
    model = os.getenv("GEMINI_LIVE_MODEL", "gemini-3.8-live")
    config = types.LiveConnectConfig(response_modalities=["AUDIO"], tools=TOOLS, system_instruction=SYSTEM,
                                     output_audio_transcription=types.AudioTranscriptionConfig())
    t0 = time.perf_counter()
    ms = lambda: round((time.perf_counter() - t0) * 1000)
    async with client.aio.live.connect(model=model, config=config) as session:
        print(f"[{ms()} ms] connected to {model}")
        await session.send_client_content(
            turns=types.Content(role="user", parts=[types.Part(text=message)]), turn_complete=True)
        print(f"[{ms()} ms] caller: {message}")
        for step in range(1, MAX_STEPS + 1):
            asked, first, text, calls, tokens = time.perf_counter(), None, [], [], None
            # One model step: read until the model calls a tool or has spoken a full turn. The SDK
            # ends the iterator at every turn boundary, including an empty one left over after a
            # tool call, so keep reading until something arrives (bounded).
            for _ in range(5):
                async for msg in session.receive():
                    if msg.usage_metadata:
                        tokens = (msg.usage_metadata.prompt_token_count, msg.usage_metadata.response_token_count)
                    if msg.tool_call:
                        calls += msg.tool_call.function_calls
                    sc = msg.server_content
                    if sc and sc.output_transcription and sc.output_transcription.text:
                        first = first or time.perf_counter()
                        text.append(sc.output_transcription.text)
                    if msg.tool_call:
                        break                            # the model is waiting for tool results
                if calls or text:
                    break
            latency = round(((first or time.perf_counter()) - asked) * 1000)
            print(f"[{ms()} ms] step {step}: model -> {len(calls)} tool call(s), tokens in/out {tokens}, "
                  f"first output {latency} ms")
            if not calls:
                print(f"           agent: {''.join(text).strip()}")
                return
            responses = []
            for fc in calls:
                args = dict(fc.args or {})
                started = time.perf_counter()
                try:
                    if fc.name == "verify_caller":
                        result = verify_caller(caller, **args)
                    elif fc.name == "get_bills":
                        result = get_bills(**args)
                    else:
                        result = {"error": f"unknown tool {fc.name}"}
                except Exception as exc:              # by hand: errors go straight back to the model
                    result = {"error": repr(exc)}
                print(f"           tool {fc.name}({json.dumps(args, ensure_ascii=False)}) -> "
                      f"{json.dumps(result, ensure_ascii=False)[:160]} [{round((time.perf_counter() - started) * 1000)} ms]")
                responses.append(types.FunctionResponse(id=fc.id, name=fc.name, response=result))
            await session.send_tool_response(function_responses=responses)
        print(f"[{ms()} ms] stopped: reached MAX_STEPS={MAX_STEPS} without a final answer")


def main():
    parser = argparse.ArgumentParser(prog="raw_loop")
    parser.add_argument("message", help="what the caller says")
    parser.add_argument("--caller", default="9847000231", help="caller ID")
    args = parser.parse_args()
    asyncio.run(run(args.caller, args.message))


if __name__ == "__main__":
    main()
