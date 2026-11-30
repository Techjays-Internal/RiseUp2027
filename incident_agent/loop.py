"""The raw agent loop (week 1, no framework).

    model call -> tool calls -> tool results -> model call -> ... -> final report

Stops when the model answers without calling a tool, or when ``max_steps``
model calls have been made; then it asks once more for a final report with
tools turned off. Every model call and tool call is recorded in a trace.

Two guards (week 2 style):
- An empty reply (no text and no tool calls) is not taken as the answer: the
  model is asked to continue, at most MAX_EMPTY_REPLIES times in a row.
- Tool results older than KEEP_FULL_ROUNDS rounds are cut to a short excerpt,
  because the whole history is re-sent on every call and cost grows with it.
"""
import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from incident_agent.tools import TOOL_SCHEMAS, Incident, ToolError, run_tool

MAX_TOOL_RESULT_CHARS = 12_000
KEEP_FULL_ROUNDS = 2          # tool results from the last N rounds stay whole
OLD_RESULT_CHARS = 1_200      # older results are cut to this many characters
MAX_EMPTY_REPLIES = 2
SHORTENED_SUFFIX = ' …[older result shortened; run the query again if you need it]'

SYSTEM_PROMPT = """You are an on-call engineer investigating a production incident.

You have read-only tools: query_logs, get_service_status and get_queue_status.
You cannot change
anything in production. Investigate step by step: form a hypothesis, check it
with a tool, and narrow down. Prefer several small, targeted log queries over
one broad one. Note which time windows the logs cover; absence of logs outside
those windows is not evidence. If a result has a "note" saying matches were
not shown, the part you did not see may hold the answer: look at it before
concluding.

Before you write the report, find WHEN the problem started:
1. Find the last moment things were still working (for example the newest
   successful task or request of the kind that is now failing).
2. Find the first moment they were broken.
3. Read the logs between those two moments: the cause is usually there.
Start in the time window where the symptom was reported. Only if the start or
the cause is not there, search the other covered windows: the cause may be
days before the symptom. If you cannot pin down the start, say what you
checked and lower your confidence.

If the problem affects only some users or one customer organisation, name them
(the user, organisation or ID from the logs), and find how their data got into
that state: look for the event that created or changed them (a signup,
invitation, import or migration) and when it happened.

Be economical: every call re-sends the whole conversation. Ask for only the
entries you need, and stop as soon as you know the cause, when it started, and
the evidence for both. Do not keep confirming what you already know.

When you have enough evidence, stop calling tools and write the report in this
format:

## Summary
What is broken, and since when.
## Root cause
The most likely cause, and your confidence (high / medium / low).
## Evidence
Bullet points. Quote the exact log lines (with timestamps) or service fields you
retrieved. Only cite what a tool returned.
## Ruled out
Causes you checked and rejected, each with the evidence.
## Impact
Which users and features are affected.
## Suggested fix
Next steps. Any action that changes production (restart, redeploy) is a
suggestion for a human to approve.

What you know about the system:

{system_map}
"""

FINALISE_PROMPT = ('You have reached the step limit. Stop investigating and write the report now, '
                   'in the required format, using only the evidence you have.')
EMPTY_REPLY_PROMPT = ('Your last reply was empty. Continue: call a tool if you need more evidence, '
                      'or write the report in the required format.')
# SubAPI glitch: Claude Code sometimes tries our tools as its own and gets its own error back, then the model
# writes that as its answer. The tools work; ask it to return the call as data (tool_calls) again.
TOOL_GLITCH_MARKER = 'no such tool available'
TOOL_GLITCH_PROMPT = ('Your tools are available. Your last reply said a tool was not available, but you made no '
                      'tool call. Return the tool call again in tool_calls (the caller runs it and sends you '
                      'the result), or write the report in the required format.')


def is_tool_glitch(text: Optional[str]) -> bool:
    """A reply that reports the backend's own 'no such tool' error instead of calling our tool."""
    return TOOL_GLITCH_MARKER in (text or '').lower()


@dataclass
class Step:
    index: int
    kind: str  # 'model' or 'tool'
    latency_ms: int
    detail: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Trace:
    incident: str
    backend: str
    model: str
    max_steps: int
    started: float
    steps: List[Step] = field(default_factory=list)
    stop_reason: str = ''
    report: str = ''
    input_tokens: int = 0
    output_tokens: int = 0
    request_chars: int = 0    # characters sent to the model, summed over calls (backend-independent cost)
    empty_replies: int = 0
    tool_glitches: int = 0    # replies that said a tool was "not available" instead of calling it (SubAPI)
    total_ms: int = 0
    loop: str = 'raw'         # which loop produced it: 'raw' or 'pydantic' (AGENT_LOOP)

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, ensure_ascii=False)


def _usage(response) -> Dict[str, Optional[int]]:
    usage = getattr(response, 'usage', None)
    return {
        'input_tokens': getattr(usage, 'prompt_tokens', None),
        'output_tokens': getattr(usage, 'completion_tokens', None),
    }


def _tool_result_text(result: Dict[str, Any]) -> str:
    text = json.dumps(result, ensure_ascii=False)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        text = text[:MAX_TOOL_RESULT_CHARS] + ' …[truncated: narrow the query]'
    return text


def _echo_tool_call(call) -> Dict[str, Any]:
    """A tool call to send back to the model, with every field the backend returned.

    Gemini adds ``extra_content.google.thought_signature`` to each call and rejects
    the next request (400) unless it comes back unchanged. Rebuilding the call from
    id, name and arguments alone drops it, so keep the whole object.
    """
    if hasattr(call, 'model_dump'):
        return call.model_dump(exclude_none=True)
    return {'id': call.id, 'type': 'function',
            'function': {'name': call.function.name, 'arguments': call.function.arguments}}


def _compact_old_results(messages: List[Dict[str, Any]], tool_round: Dict[int, int], current_round: int) -> None:
    """Cuts tool results older than KEEP_FULL_ROUNDS rounds to a short excerpt (in place)."""
    for index, round_number in list(tool_round.items()):
        if current_round - round_number >= KEEP_FULL_ROUNDS:
            content = messages[index]['content']
            if len(content) > OLD_RESULT_CHARS:
                messages[index]['content'] = content[:OLD_RESULT_CHARS] + SHORTENED_SUFFIX
            del tool_round[index]


def investigate(client, model: str, incident: Incident, report: Optional[str] = None,
                max_steps: int = 15, backend: str = '') -> Trace:
    """Runs the loop on one incident and returns the trace (the final report is in ``trace.report``)."""
    started = time.monotonic()
    trace = Trace(incident=incident.path.name, backend=backend, model=model, max_steps=max_steps,
                  started=time.time())
    messages: List[Dict[str, Any]] = [
        {'role': 'system', 'content': SYSTEM_PROMPT.format(system_map=incident.system_map)},
        {'role': 'user', 'content': report or incident.report},
    ]

    def call_model(**kwargs):
        trace.request_chars += sum(len(json.dumps(m, ensure_ascii=False)) for m in messages)
        t0 = time.monotonic()
        response = client.chat.completions.create(model=model, messages=messages, **kwargs)
        usage = _usage(response)
        trace.input_tokens += usage['input_tokens'] or 0
        trace.output_tokens += usage['output_tokens'] or 0
        return response, int((time.monotonic() - t0) * 1000), usage

    model_calls = 0
    empty_in_a_row = 0
    glitches_in_a_row = 0
    tool_round: Dict[int, int] = {}   # index of each tool message in `messages` -> round it came from
    while True:
        if model_calls >= max_steps:
            messages.append({'role': 'user', 'content': FINALISE_PROMPT})
            response, ms, usage = call_model(tools=TOOL_SCHEMAS, tool_choice='none')
            trace.steps.append(Step(len(trace.steps) + 1, 'model', ms, {**usage, 'finalise': True}))
            trace.report = response.choices[0].message.content or ''
            trace.stop_reason = 'max_steps'
            break

        response, ms, usage = call_model(tools=TOOL_SCHEMAS, tool_choice='auto')
        model_calls += 1
        message = response.choices[0].message
        tool_calls = message.tool_calls or []
        trace.steps.append(Step(len(trace.steps) + 1, 'model', ms, {
            **usage,
            'text': (message.content or '')[:500],
            'tool_calls': [{'name': c.function.name, 'arguments': c.function.arguments} for c in tool_calls],
        }))

        if not tool_calls and not (message.content or '').strip():
            trace.empty_replies += 1
            empty_in_a_row += 1
            trace.steps[-1].detail['empty'] = True
            if empty_in_a_row > MAX_EMPTY_REPLIES:
                model_calls = max_steps   # give up investigating; force the final report next
            else:
                messages.append({'role': 'user', 'content': EMPTY_REPLY_PROMPT})
            continue
        empty_in_a_row = 0

        if not tool_calls and is_tool_glitch(message.content):
            trace.tool_glitches += 1
            glitches_in_a_row += 1
            trace.steps[-1].detail['tool_glitch'] = True
            if glitches_in_a_row > MAX_EMPTY_REPLIES:
                model_calls = max_steps   # give up; force the final report next
            else:
                messages.append({'role': 'user', 'content': TOOL_GLITCH_PROMPT})
            continue
        glitches_in_a_row = 0

        if not tool_calls:
            trace.report = message.content or ''
            trace.stop_reason = 'answered'
            break

        messages.append({
            'role': 'assistant',
            'content': message.content,
            'tool_calls': [_echo_tool_call(c) for c in tool_calls],
        })
        for call in tool_calls:
            t0 = time.monotonic()
            try:
                arguments = json.loads(call.function.arguments or '{}')
                result = run_tool(incident, call.function.name, arguments)
                ok = True
            except (ToolError, json.JSONDecodeError) as exc:
                result = {'error': str(exc)}
                ok = False
            text = _tool_result_text(result)
            trace.steps.append(Step(len(trace.steps) + 1, 'tool', int((time.monotonic() - t0) * 1000), {
                'name': call.function.name, 'arguments': call.function.arguments, 'ok': ok,
                'result_chars': len(text),
                'total_matches': result.get('total_matches') if isinstance(result, dict) else None,
                'result_preview': text[:300],
            }))
            messages.append({'role': 'tool', 'tool_call_id': call.id, 'content': text})
            tool_round[len(messages) - 1] = model_calls
        _compact_old_results(messages, tool_round, model_calls)

    trace.total_ms = int((time.monotonic() - started) * 1000)
    return trace
