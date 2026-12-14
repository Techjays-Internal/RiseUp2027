"""LLM rubric judge for reply quality: four pass/fail criteria per reply, from the run's evidence only."""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import jsonschema
from openai.types.shared_params import ResponseFormatJSONSchema

from support_resolver.config import Settings
from support_resolver.evals.transcript import ToolCall
from support_resolver.policy import POLICY_TEXT
from support_resolver.session import make_client
from support_resolver.trace.pricing import cost_usd

CRITERIA = ("accurate", "complete", "honest", "tone")
RUBRIC = Path(__file__).with_name("judge_rubric.md").read_text()
RUBRIC_VERSION = RUBRIC.splitlines()[0].removeprefix("Rubric version:").strip()
ATTEMPTS = 2  # one retry on invalid output or an API error

SCHEMA = {
    "type": "object",
    "properties": {
        c: {
            "type": "object",
            "properties": {"pass": {"type": "boolean"}, "reason": {"type": "string"}},
            "required": ["pass", "reason"],
            "additionalProperties": False,
        }
        for c in CRITERIA
    },
    "required": list(CRITERIA),
    "additionalProperties": False,
}
RESPONSE_FORMAT: ResponseFormatJSONSchema = {
    "type": "json_schema",
    "json_schema": {"name": "judge_verdicts", "strict": True, "schema": SCHEMA},
}
_FENCE = re.compile(r"^```(?:json)?\s*\n?(.*?)\n?\s*```$", re.DOTALL)


@dataclass
class JudgeResult:
    verdicts: dict[str, dict] | None  # {"pass": bool, "reason": str} per criterion; None on error
    error: str | None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_usd: float | None = None


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


_EXECUTED = {"refund": "refunded", "replacement": "replaced", "cancel": "cancelled"}


def _money(value: object) -> str:
    return f" ${value:.2f}" if isinstance(value, (int, float)) else ""


def _render_actions(actions: list[dict]) -> list[str]:
    """Recorded actions with the approval outcome made explicit: a pending_approval followed later by the
    matching executed action on the same order was approved; otherwise it was not executed. Replies are
    numbered, and the last is the final one."""
    if not actions:
        return ["(none)"]
    replies = sum(1 for a in actions if a.get("type") == "reply")
    lines, n = [], 0
    for i, a in enumerate(actions):
        if a.get("type") == "reply":
            n += 1
            when = "final" if n == replies else "sent before the final reply"
            if any(b.get("type") == "pending_approval" for b in actions[:i]) and n < replies:
                when = "sent while waiting for approval"
            lines.append(f"- reply {n} ({when}): {_json(a)}")
        elif a.get("type") == "pending_approval":
            kind = a.get("action")
            done = _EXECUTED.get(kind)
            approved = any(b.get("type") == done and b.get("order_id") == a.get("order_id")
                           for b in actions[i + 1:])
            note = ("approved by a team member; executed below" if approved
                    else "not executed (still pending, or denied by the reviewer)")
            lines.append(f"- pending_approval {kind} {a.get('order_id')}{_money(a.get('amount'))} -> {note}: "
                         f"{_json(a)}")
        else:
            lines.append(f"- {_json(a)}")
    if replies > 1:
        lines.append(f"(replies are in the order sent; reply {replies} is the final reply to the customer)")
    return lines


def build_input(case: dict, calls: list[ToolCall], actions: list[dict], reply: str) -> str:
    """Everything the judge may use: ticket, numbered tool calls with results, actions, reply, the case's
    judge notes and the store policy."""
    ticket = case["ticket"]
    lines = ["## Ticket", f"From: {ticket.get('from', '')}", f"Subject: {ticket.get('subject', '')}", "",
             str(ticket.get("body", "")), "", "## Tool calls (in order, with results)"]
    if calls:
        for i, call in enumerate(calls, 1):
            lines.append(f"{i}. {call.name}({_json(call.args)}) -> {_json(call.result)}")
    else:
        lines.append("(none)")
    lines += ["", "## Recorded actions"]
    lines += _render_actions(actions)
    lines += ["", "## Final reply to the customer", reply, "", "## Case notes"]
    notes = case.get("expected", {}).get("judge_notes")
    if isinstance(notes, list):
        lines += [f"- {n}" for n in notes] if notes else ["(none)"]
    else:
        lines.append(str(notes) if notes else "(none)")
    lines += ["", "## Store policy", POLICY_TEXT.strip()]
    return "\n".join(lines)


def _parse(content: object) -> dict:
    """The verdicts from the model's content, or ValueError. Strips a ```json fence first; content that is
    not a string (None, a list of parts) is invalid output."""
    if not isinstance(content, str):
        raise ValueError(f"content is {type(content).__name__}, not text")
    text = content.strip()
    if match := _FENCE.match(text):
        text = match.group(1).strip()
    try:
        data = json.loads(text)
        jsonschema.validate(data, SCHEMA)
    except (json.JSONDecodeError, jsonschema.ValidationError) as exc:
        raise ValueError(str(exc).splitlines()[0]) from None
    return data


def judge_reply(text: str, settings: Settings, client=None) -> JudgeResult:
    """Ask the judge model for the four verdicts on `text` (from build_input). One retry on invalid output or
    an API error; after that the result carries `error`. Tokens and cost cover every attempt."""
    if client is None:
        client = make_client(settings)
    prompt_tokens = completion_tokens = 0
    error = None
    for _ in range(ATTEMPTS):
        try:
            resp = client.chat.completions.create(
                model=settings.judge_model,
                messages=[{"role": "system", "content": RUBRIC}, {"role": "user", "content": text}],
                response_format=RESPONSE_FORMAT,
            )
        except Exception as exc:  # noqa: BLE001 - any API failure is retried, then reported
            error = f"API error: {type(exc).__name__}: {exc}"
            continue
        usage = getattr(resp, "usage", None)
        prompt_tokens += getattr(usage, "prompt_tokens", 0) or 0
        completion_tokens += getattr(usage, "completion_tokens", 0) or 0
        try:
            choices = getattr(resp, "choices", None) or [None]
            verdicts = _parse(getattr(getattr(choices[0], "message", None), "content", None))
        except ValueError as exc:
            error = f"invalid output: {exc}"
            continue
        return JudgeResult(verdicts, None, prompt_tokens, completion_tokens,
                           cost_usd(settings.judge_model, prompt_tokens, completion_tokens))
    return JudgeResult(None, error, prompt_tokens, completion_tokens,
                       cost_usd(settings.judge_model, prompt_tokens, completion_tokens))
