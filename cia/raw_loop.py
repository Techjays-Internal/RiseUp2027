"""Week 1 baseline: a hand-written agent loop with no framework.

model call -> tool call -> tool result -> repeat, until the model gives a final answer or
the step limit is hit. Everything a framework would give us (state, retries, routing) is
done by hand here, which is the point of the comparison in DECISIONS.md.
"""

import json

from pydantic import ValidationError

from cia import config
from cia.common import (
    STATUS_RANK,
    TOOL_RESULT_PREFIX,
    fit_context,
    make_result,
    read_notice,
    screen_code,
    screen_for_injection,
)
from cia.graph import evidence_problem
from cia.llm import LLM, LLMError
from cia.prompts import RAW_AGENT
from cia.schemas import Verdict
from cia.tools import call_tool, tool_descriptions
from cia.tracing import Tracer

MAX_RESULT_CHARS = 6000


def check_final(verdicts: list[Verdict], tracer: Tracer) -> list[Verdict]:
    """Make the model's final answer safe before reporting it:
    - verdicts for projects that do not exist are dropped;
    - duplicate verdicts keep the most cautious one;
    - made-up evidence turns the verdict into NEEDS_REVIEW;
    - every project the model forgot is added as NEEDS_REVIEW (never a silent all clear)."""
    projects = {p["name"]: p["files"] for p in (call_tool("list_projects", {})["data"] or [])}
    chosen: dict[str, Verdict] = {}
    for v in verdicts:
        if v.project not in projects:
            tracer.log("validate", "guard", input=v.project, error="verdict for unknown project dropped")
            continue
        problem = evidence_problem(v.project, v, projects[v.project])
        if problem:
            tracer.log("validate", "guard", input=v.project, error=problem)
            v = Verdict(project=v.project, status="NEEDS_REVIEW", severity="medium",
                        reason=f"Agent's evidence could not be verified ({problem}); needs a human.")
        old = chosen.get(v.project)
        if old is None or STATUS_RANK[v.status] < STATUS_RANK[old.status]:
            chosen[v.project] = v
    for name in projects:
        if name not in chosen:
            tracer.log("validate", "guard", input=name, error="project missing from final answer")
            chosen[name] = Verdict(project=name, status="NEEDS_REVIEW", severity="medium",
                                   reason="Agent gave no verdict for this project; needs a human.")
    return list(chosen.values())


def run(notice_path: str) -> dict:
    """Run the no-framework baseline agent on one notice file and return the result dict."""
    tracer = Tracer("raw", notice_path)
    llm = LLM(tracer)
    notice_text = read_notice(notice_path)

    flagged = screen_for_injection(notice_text)
    tracer.log("screen", "guard", input="regex screen of raw notice", output=flagged)

    messages = [
        {"role": "system", "content": RAW_AGENT.replace("{tools}", tool_descriptions())},
        {"role": "user", "content": f"<notice>\n{notice_text}\n</notice>\n\n"
                                    "Decide for every project whether it is affected."},
    ]
    seen_calls: set[str] = set()
    code_flags: list[str] = []

    for step in range(1, config.MAX_STEPS + 1):
        if fit_context(messages, config.MAX_CONTEXT_CHARS):
            tracer.log("context", "guard", input="context trimmed", error="older tool results removed")
            seen_calls.clear()  # removed results may be requested again
        try:
            reply = llm.chat_json(messages, node=f"raw_step_{step}")
        except LLMError as exc:
            return make_result("raw", None, [], flagged, tracer, error=str(exc),
                               suspicious_in_code=code_flags)
        messages.append({"role": "assistant", "content": json.dumps(reply)})

        if reply.get("action") == "final":
            verdicts, problems = [], []
            for item in reply.get("verdicts", []):
                try:
                    verdicts.append(Verdict.model_validate(item))
                except ValidationError as exc:
                    problems.append(f"{item.get('project', '?')}: {exc.errors()[0]['msg']}")
            if problems and step < config.MAX_STEPS:
                tracer.log("validate", "guard", input="final answer", error="; ".join(problems))
                messages.append({"role": "user", "content": "Some verdicts are invalid: "
                                 + "; ".join(problems) + ". Send the full final answer again."})
                continue
            suspicious = flagged + [s for s in reply.get("suspicious_instructions", [])
                                    if s not in flagged]
            return make_result("raw", None, check_final(verdicts, tracer), suspicious, tracer,
                               suspicious_in_code=code_flags)

        if reply.get("action") != "tool":
            messages.append({"role": "user", "content":
                             'Reply with {"action": "tool", ...} or {"action": "final", ...}.'})
            continue

        name, args = reply.get("tool", ""), reply.get("args") or {}
        key = f"{name}:{json.dumps(args, sort_keys=True)}"
        if key in seen_calls:  # loop detection: same tool with same arguments
            tracer.log("loop_guard", "guard", input=key, error="repeated identical tool call")
            messages.append({"role": "user", "content": "You already made this exact call and "
                             "have its result above. Use it, or move on to the final answer."})
            continue
        seen_calls.add(key)

        result = call_tool(name, args)
        if result["ok"] and name in ("read_file", "search_code"):
            data = result["data"]
            body = (data["content"] if name == "read_file"
                    else "\n".join(h["text"] for h in data["hits"]))
            label = data["file"] if name == "read_file" else "search hits"
            for f in screen_code(str(args.get("project", "?")), {label: body}):
                if f not in code_flags:
                    code_flags.append(f)
                    tracer.log("screen_code", "guard", input=name, output=f)
        text = json.dumps(result)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...[truncated]"
        tracer.log(f"tool:{name}", "tool", input=args, output=text,
                   error=result["error"] if not result["ok"] else None)
        messages.append({"role": "user", "content": f"{TOOL_RESULT_PREFIX} {name}: {text}"})

    return make_result("raw", None, [], flagged, tracer, suspicious_in_code=code_flags,
                       error=f"stopped: hit the {config.MAX_STEPS}-step limit without a final answer")
