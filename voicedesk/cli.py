"""Command line entry points.

    python -m voicedesk.cli call  [--caller 9847000231]   talk to the agent by typing (#digits = keypad)
    python -m voicedesk.cli demo                          three scripted calls, no input needed
    python -m voicedesk.cli check                         check keys, model access and the database
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .config import load_settings
from .domain import load_domain
from .logs import quiet_logs

DEMO_CALLS = [
    {"title": "English: is it only my house? Neighbours reported it; caller joins (me too), crew dispatched",
     "caller": "9847000250",
     "turns": ["Hi, the power just went off. Is it only my house or the whole area?", "Yes, my home in Kaloor",
               "Yes, add me to it", "Yes, send me an SMS", "Thanks, bye"]},
    {"title": "Malayalam: unknown number, caller names the place; no consumer number needed",
     "caller": "9000012345",
     "turns": ["കലൂരിൽ കറന്റ് പോയി. അവിടെ എല്ലാവർക്കും പോയോ?", "ശരി, എന്റെ പരാതിയും ചേർക്കൂ", "വേണ്ട, നന്ദി"]},
    {"title": "English: payment not credited, dispute confirmed on the keypad", "caller": "9847000232",
     "turns": ["Hi, my bill shows my last payment as unpaid", "My consumer number is 1004500232",
               "Yes please raise a dispute", "#1", "Thank you"]},
]


def _print(who: str, text: str):
    if text:
        print(f"  {who:>6}: {text}")


async def run_scripted(settings, domain, caller: str | None, turns: list[str], title: str = ""):
    from .text_call import TextCall
    call = TextCall(settings, domain, caller, channel="demo", meta={"title": title})
    if title:
        print(f"\n=== {title}  (caller ID {caller or 'unknown'})")
    _print("agent", await call.start())
    for turn in turns:
        if turn.startswith("#"):
            _print("keypad", turn[1:])
            _print("agent", await call.press(turn[1:]))
        else:
            _print("caller", turn)
            _print("agent", await call.say(turn))
        if call.session.ended:
            break
    await call.hang_up()
    s = call.call.tracer.summary()
    print(f"  outcome: {json.dumps(call.harness.outcome()['disposition'], ensure_ascii=False)}")
    print(f"  {s['tool_calls']} tool calls, {s['guards_triggered']} guards, {s['tokens_in']}+{s['tokens_out']} tokens, "
          f"median first output {s['first_output_ms_median']} ms, est. ${s['cost_usd_estimate']}")
    print(f"  trace: {call.call.tracer.path}")
    return call


async def interactive(settings, domain, caller: str | None):
    from .text_call import TextCall
    call = TextCall(settings, domain, caller, channel="cli")
    print(f"Calling {domain.config['name']} as {caller or 'an unknown number'} "
          f"({settings.provider}: {settings.model}). Type to speak, #digits for the keypad, /bye to hang up.\n")
    _print("agent", await call.start())
    loop = asyncio.get_running_loop()
    while not call.session.ended:
        line = (await loop.run_in_executor(None, lambda: input("   you: "))).strip()
        if not line:
            continue
        if line in {"/bye", "/quit", "/exit"}:
            break
        if line.startswith("#"):
            _print("agent", await call.press(line[1:]))
        else:
            _print("agent", await call.say(line))
    await call.hang_up()
    print(f"\nOutcome: {json.dumps(call.harness.outcome(), ensure_ascii=False)}\nTrace: {call.call.tracer.path}")


async def check(settings, domain):
    """Keys, model access and data, without starting a call."""
    from google import genai
    ok = True
    print(f"provider={settings.provider} model={settings.model} domain={domain.name}")
    domain.ensure_db()
    n = domain.connect().execute("SELECT count(*) FROM consumers").fetchone()[0]
    print(f"[ok] database {domain.db_path.name}: {n} accounts")
    print(f"[ok] {len(domain.tools)} domain tools: {', '.join(t.name for t in domain.tools)}")
    try:
        key = settings.require_key()
        if settings.provider == "gemini":
            client = genai.Client(api_key=key, http_options={"api_version": settings.gemini_api_version})
            async with client.aio.live.connect(model=settings.gemini_model,
                                               config={"response_modalities": ["AUDIO"]}):
                pass
            print(f"[ok] Gemini Live session opened with {settings.gemini_model}")
        else:
            print("[skip] OpenAI Realtime access is checked on the first call")
    except SystemExit as exc:
        print(f"[fail] {exc}"); ok = False
    except Exception as exc:
        print(f"[fail] could not open a live session: {exc}"); ok = False
    return ok


def main():
    parser = argparse.ArgumentParser(prog="voicedesk")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_call = sub.add_parser("call", help="interactive text call")
    p_call.add_argument("--caller", default=None, help="caller ID to call from (default: unknown number)")
    sub.add_parser("demo", help="scripted demo calls")
    sub.add_parser("check", help="check keys, model access and data")
    args = parser.parse_args()

    quiet_logs()
    settings = load_settings()
    domain = load_domain(settings.domain)
    if args.cmd == "call":
        asyncio.run(interactive(settings, domain, args.caller))
    elif args.cmd == "demo":
        async def demo():
            for c in DEMO_CALLS:
                await run_scripted(settings, domain, c["caller"], c["turns"], c["title"])
        asyncio.run(demo())
    elif args.cmd == "check":
        sys.exit(0 if asyncio.run(check(settings, domain)) else 1)


if __name__ == "__main__":
    main()
