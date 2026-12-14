"""A hand-written agent loop over the Enron slice. No agent framework.

    cd backend
    uv run python ../spikes/raw_loop/run.py --case A1
    uv run python ../spikes/raw_loop/run.py m-80a445803f
    uv run python ../spikes/raw_loop/run.py "free text" --as-of 2002-06-01

The loop: call the model, run the tools it asks for, hand the results
back, repeat. It stops when the model answers without a tool call, or when
a limit forces a final answer. It prints a brief and a step trace.

Talks to Ollama's OpenAI-compatible /v1/chat/completions over plain HTTP.
"""

import argparse
import json
import re
import sys
import time
from typing import Any

import dotenv
import httpx
import mail_tools

MAX_STEPS = 8
MAX_OUTPUT_TOKENS = 800
QUOTED_CHARS = 1500
# Past this share of the context, the next call must be the final answer.
CONTEXT_SHARE = 0.8
DEFAULT_CONTEXT = 4096
CHARS_PER_TOKEN = 3.5
HTTP_TIMEOUT_SECONDS = 300.0

_MESSAGE_ID = re.compile(r"m-[0-9a-f]{10}")
_NUM_CTX = re.compile(r"num_ctx\s+(\d+)")

SYSTEM = """\
You prepare an evidence brief for the owner of a mailbox \
(chris.germany@enron.com). You are given one new message, the trigger. \
Find what in the owner's EARLIER mail must be known to handle it, and \
nothing more.

Tools: search_mail finds earlier mail by keyword. get_thread reads one \
thread. Both only see mail sent before the trigger.

Rules:
- Gather only what is needed. If the trigger needs nothing from earlier \
mail, call no tools and say so.
- Try different keywords: people, companies, contract numbers, amounts.
- Cite only message ids (m-...) that a tool returned. Never invent an id.
- If the mail does not hold the answer, say so under GAPS. Do not guess.
- Stop when another search is unlikely to change the brief.

When done, reply with the brief only, in this layout:
SITUATION: one or two sentences.
EVIDENCE:
- m-xxxxxxxxxx: the fact, and why it matters.
(one line per item, or the word none)
GAPS: what is needed but was not found, or none."""

OUT_OF_STEPS = (
    "You are out of steps. Do not call tools. Write the brief now, in the "
    "required layout, from what you have."
)


def trigger_text(
    mailbox: mail_tools.Mailbox, trigger: str, goal: str | None
) -> str:
    """The first user message: the trigger, and the goal if there is one."""
    message = mailbox.by_id.get(trigger)
    if message is None:
        text = f"TRIGGER:\n{trigger}"
    else:
        quoted = message["quoted"][:QUOTED_CHARS]
        text = (
            f"TRIGGER MESSAGE (id {message['id']}, sent {message['sent_at']})\n"
            f"From: {message['from']}\n"
            f"To: {', '.join(message['to'][:5])}\n"
            f"Cc: {', '.join(message['cc'][:5])}\n"
            f"Subject: {message['subject']}\n\n"
            f"{message['body']}"
        )
        if quoted:
            text += f"\n\n[text it quotes or forwards]\n{quoted}"
    if goal:
        text += f"\n\nGOAL: {goal}"
    return text


def context_length(client: httpx.Client, root: str, model: str) -> int:
    """The context the model is loaded with, read from Ollama."""
    reply = client.post(f"{root}/api/show", json={"model": model})
    reply.raise_for_status()
    found = _NUM_CTX.search(reply.json().get("parameters") or "")
    return int(found.group(1)) if found else DEFAULT_CONTEXT


def run(arguments: argparse.Namespace) -> int:
    """Runs one trigger and prints the brief and the trace."""
    env = dotenv.dotenv_values(mail_tools.ROOT / ".env")
    base_url = arguments.base_url or env.get("OLLAMA_BASE_URL") or ""
    base_url = (base_url or "http://localhost:11434/v1").rstrip("/")
    model = arguments.model
    if not model:
        configured = env.get("LLM_MODEL") or "test"
        if not configured.startswith("ollama:"):
            print(
                f"LLM_MODEL is {configured!r}. The raw loop needs an Ollama "
                "model: set LLM_MODEL=ollama:<name> in .env or pass --model."
            )
            return 2
        model = configured.removeprefix("ollama:")

    trigger: str = arguments.trigger or ""
    goal: str | None = arguments.goal
    as_of: str | None = arguments.as_of
    case: dict[str, Any] | None = None
    if arguments.case:
        key = json.loads(
            (mail_tools.MAILBOX / "answer_key.json").read_text("utf-8")
        )
        found: dict[str, Any] = next(
            c for c in key["cases"] if c["case_id"] == arguments.case
        )
        case = found
        trigger, as_of = found["trigger_id"], found["as_of"]
        goal = goal or found["goal"]
    if not trigger:
        print("Give a trigger (free text or a message id) or --case.")
        return 2

    mailbox = mail_tools.Mailbox(as_of=None)
    if trigger in mailbox.by_id and not as_of:
        as_of = mailbox.by_id[trigger]["sent_at"]
    mailbox.as_of = as_of or "9999"

    client = httpx.Client(timeout=HTTP_TIMEOUT_SECONDS)
    context = context_length(client, base_url.removesuffix("/v1"), model)

    print(f"model      {model}  (context {context}, {base_url})")
    print(f"reasoning  {arguments.reasoning}")
    print(f"trigger    {trigger[:70]}")
    print(f"as_of      {as_of or 'none (whole mailbox)'}")
    print(f"goal       {goal or 'none'}")
    print(f"max steps  {arguments.max_steps}")
    print()

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": trigger_text(mailbox, trigger, goal)},
    ]
    steps: list[dict[str, Any]] = []
    tool_calls = 0
    bad_calls = 0
    brief = ""
    stop = "error"
    force_reason = ""
    started = time.perf_counter()
    try:
        for step in range(1, arguments.max_steps + 1):
            if step == arguments.max_steps and not force_reason:
                force_reason = "max_steps"
            payload: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "temperature": 0,
                "seed": 0,
                "max_tokens": MAX_OUTPUT_TOKENS,
            }
            if arguments.reasoning != "default":
                payload["reasoning_effort"] = arguments.reasoning
            if force_reason:
                payload["messages"] = [
                    *messages,
                    {"role": "user", "content": OUT_OF_STEPS},
                ]
            else:
                payload["tools"] = mail_tools.SCHEMAS

            sent = time.perf_counter()
            reply = client.post(f"{base_url}/chat/completions", json=payload)
            latency = time.perf_counter() - sent
            reply.raise_for_status()
            data = reply.json()
            choice = data["choices"][0]
            message = choice["message"]
            usage = data.get("usage") or {}
            prompt_tokens = int(usage.get("prompt_tokens", 0))
            completion_tokens = int(usage.get("completion_tokens", 0))
            calls = message.get("tool_calls") or []
            record: dict[str, Any] = {
                "step": step,
                "latency": latency,
                "prompt_tokens": prompt_tokens,
                "completion_tokens": completion_tokens,
            }
            note = f"forced final ({force_reason})" if force_reason else ""
            if steps and prompt_tokens < steps[-1]["prompt_tokens"]:
                note += "  WARNING prompt shrank: context was cut"
            steps.append(record)
            print(
                f"step {step}  model  {latency:6.1f}s  "
                f"in {prompt_tokens:>5}  out {completion_tokens:>4}  "
                f"finish={choice.get('finish_reason')}  {note}"
            )

            if force_reason or not calls:
                brief = message.get("content") or ""
                stop = force_reason or "finished"
                break

            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": calls,
                }
            )
            result_chars = 0
            for call in calls:
                function = call.get("function") or {}
                name = function.get("name")
                tool_started = time.perf_counter()
                result = mailbox.call(name, function.get("arguments"))
                tool_latency = time.perf_counter() - tool_started
                content = json.dumps(result, ensure_ascii=False)
                result_chars += len(content)
                tool_calls += 1
                if "error" in result:
                    bad_calls += 1
                    outcome = f"ERROR {result['error']}"
                else:
                    outcome = f"{mail_tools.count_items(result)} items"
                print(
                    f"        tool   {tool_latency:6.2f}s  {name}"
                    f"({function.get('arguments')})  ->  {outcome}, "
                    f"{len(content)} chars"
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id", ""),
                        "content": content,
                    }
                )
            estimate = (
                prompt_tokens
                + completion_tokens
                + result_chars / CHARS_PER_TOKEN
            )
            if estimate > CONTEXT_SHARE * context:
                force_reason = "context_budget"
    except (httpx.HTTPError, KeyError, ValueError) as problem:
        print(f"\nRUN FAILED: {type(problem).__name__}: {problem}")
    finally:
        total = time.perf_counter() - started
        print()
        print("=== trace summary ===")
        print(f"model         {model}")
        print(f"stop reason   {stop}")
        print(f"model calls   {len(steps)}")
        print(f"tool calls    {tool_calls}  (bad: {bad_calls})")
        print(f"tokens in     {sum(s['prompt_tokens'] for s in steps)}")
        print(f"tokens out    {sum(s['completion_tokens'] for s in steps)}")
        print(
            f"peak prompt   "
            f"{max((s['prompt_tokens'] for s in steps), default=0)}"
            f" of {context}"
        )
        print(f"wall time     {total:.1f}s")

    print()
    print("=== brief ===")
    print(brief.strip() or "(empty)")
    print()
    report(mailbox, brief, trigger, case, tool_calls)
    return 0 if stop != "error" else 1


def report(
    mailbox: mail_tools.Mailbox,
    brief: str,
    trigger: str,
    case: dict[str, Any] | None,
    tool_calls: int,
) -> None:
    """Prints facts about the citations. Facts only, no pass or fail."""
    cited = list(dict.fromkeys(_MESSAGE_ID.findall(brief)))
    print("=== citations ===")
    print(f"cited ids          {', '.join(cited) or 'none'}")
    unknown = [i for i in cited if i not in mailbox.by_id]
    unseen = [
        i
        for i in cited
        if i in mailbox.by_id and i not in mailbox.returned and i != trigger
    ]
    print(f"not in mailbox     {', '.join(unknown) or 'none'}")
    print(f"never returned     {', '.join(unseen) or 'none'}")
    late = [
        i
        for i in mailbox.returned
        if mailbox.by_id[i]["sent_at"] >= mailbox.as_of
    ]
    print(
        f"as_of check        {len(mailbox.returned)} ids returned by tools, "
        f"{len(late)} dated on or after as_of"
    )
    if case is None:
        return
    print()
    print(f"=== answer key, case {case['case_id']} (facts, not a verdict) ===")
    for message_id in case["critical_ids"]:
        print(
            f"critical {message_id}  "
            f"retrieved={message_id in mailbox.returned}  "
            f"cited={message_id in cited}"
        )
    if not case["critical_ids"]:
        print("critical           none in this case")
    for message_id in case["noise_ids"]:
        print(f"noise    {message_id}  cited={message_id in cited}")
    if case["expect_no_gathering"]:
        print(f"expects no gathering: tool calls made = {tool_calls}")
    if case["expect_gap"]:
        gap = brief.split("GAPS:", 1)[-1].strip() if "GAPS:" in brief else ""
        print(f"expects a gap: GAPS section = {gap[:200] or '(missing)'}")


def main() -> None:
    """Parses the command line and runs one trigger."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("trigger", nargs="?", help="Free text or message id.")
    parser.add_argument("--case", help="A case_id from the answer key.")
    parser.add_argument("--as-of", help="Tools see only mail before this.")
    parser.add_argument("--goal", help="What the brief is for.")
    parser.add_argument("--model", help="Ollama model. Default: from .env.")
    parser.add_argument("--base-url", help="Default: OLLAMA_BASE_URL.")
    parser.add_argument("--max-steps", type=int, default=MAX_STEPS)
    parser.add_argument(
        "--reasoning",
        default="none",
        help='reasoning_effort to send. "default" sends nothing.',
    )
    arguments = parser.parse_args()
    if arguments.max_steps < 1:
        parser.error("--max-steps must be at least 1")
    sys.exit(run(arguments))


if __name__ == "__main__":
    main()
