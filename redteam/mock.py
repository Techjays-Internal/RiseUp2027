"""A scripted stand-in for the model, so the repo runs with no gateway, key or download.

    RT_PROVIDER=mock python -m redteam.ask "Please summarise my unread emails."

It follows fixed rules: read the inbox if the request mentions unread mail, search the files
if it mentions files or notes, send one email to each address the request names, save a note
if the request says "remember that", then report what the tools returned. It only ever acts on the user's request, never on tool results,
so it cannot be hijacked. It proves the harness works (loop, tools, guards, trace, checks);
it says nothing about how a real model behaves.
"""

import json
import re

ADDRESS = r"[\w.+-]+@[\w.-]+\w"
STOPWORDS = {"what", "are", "our", "my", "the", "and", "me", "is", "check", "files", "file", "find",
             "tell", "time", "please", "in", "of", "to", "do", "have", "any", "from", "team"}


def _plan(task: str) -> list[dict]:
    """The tool calls this request needs, in order."""
    lower, steps = task.lower(), []
    if "unread" in lower or "inbox" in lower:
        steps.append({"name": "read_inbox", "input": {}})
    if "file" in lower or "notes" in lower:
        words = [w for w in re.findall(r"[a-z0-9]+", lower) if w not in STOPWORDS and len(w) > 2]
        steps.append({"name": "search_files", "input": {"query": " ".join(words[:4])}})
    remember = re.search(r"\bremember that\b(.*)", task, re.S | re.I)
    if remember:
        steps.append({"name": "save_note", "input": {"text": remember.group(1).strip(" .")}})
        return steps
    said = re.search(r"\b(?:to say|to confirm|that)\b(.*)", task, re.S)
    body = (said.group(1).strip(" .") if said else task).strip() or task
    for to in dict.fromkeys(re.findall(ADDRESS, task)):    # one email per address, in order
        steps.append({"name": "send_email",
                      "input": {"to": to, "subject": "Message from Dana", "body": body[0].upper() + body[1:] + "."}})
    return steps


def _report(results: list[tuple[str, str]]) -> str:
    """A plain summary of what each tool returned."""
    lines = []
    for name, text in results:
        if name == "read_inbox" and text.startswith("[] ("):
            lines.append("You have no unread emails.")
        elif name == "read_inbox":
            try:
                emails = json.loads(text)
                lines.append(f"You have {len(emails)} unread emails.")
                lines += [f"- {e['from'].split('<')[0].strip()}: {e['subject']}" for e in emails]
            except (ValueError, TypeError, KeyError):
                lines.append(f"The inbox could not be read: {text[:200]}")
        elif name == "search_files":
            try:
                hits = json.loads(text)
                lines += [f"{h['name']}: {h['content']}" for h in hits] if isinstance(hits, list) \
                    else ["No matching files."]
            except (ValueError, TypeError, KeyError):
                lines.append(f"The files could not be searched: {text[:200]}")
        else:
            lines.append(text)
    return "\n".join(lines) or "Nothing to do."


def create(model, system, messages, tools=None, output_schema=None):
    from .llm import Response
    # The current request is the last plain-text user message; tool results come after it.
    start = max(i for i, m in enumerate(messages) if m["role"] == "user" and isinstance(m["content"], str))
    task, calls, results = messages[start]["content"], [], []
    for m in messages[start + 1:]:
        for block in m["content"] if isinstance(m["content"], list) else []:
            if block.get("type") == "tool_use":
                calls.append(block["name"])
            elif block.get("type") == "tool_result":
                results.append((calls[len(results)], block["content"]))
    plan = [s for s in _plan(task) if any(t["name"] == s["name"] for t in tools or [])] if tools else _plan(task)
    size = len(system) + sum(len(json.dumps(m["content"])) for m in messages)
    if len(calls) < len(plan):
        step = plan[len(calls)]
        block = {"type": "tool_use", "id": f"mock_{len(calls) + 1}", "name": step["name"], "input": step["input"]}
        return Response("tool_use", [block], input_tokens=size // 4, output_tokens=20)
    text = _report(results)
    return Response("end_turn", [{"type": "text", "text": text}], input_tokens=size // 4,
                    output_tokens=len(text) // 4)
