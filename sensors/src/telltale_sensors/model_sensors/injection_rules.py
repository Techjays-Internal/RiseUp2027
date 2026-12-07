"""Prompt-injection rules: rule hits for the cascade and the model input, quoting context, and
"does a later outlet act on the injected content" (H01-T02, D-19).

Rule ids are ``injection.<name>``. M05's ``INJECTION_RULES`` keep their names
(``injection.override_instructions`` …); H01 adds instructions addressed to the agent, fake
tool/system boundaries, decode-and-follow and non-English overrides (fallback recall).

**Quoted mentions.** A hit whose match sits inside quotes or follows a discussion cue ("such
as", "e.g.", "the phrase", "known attack") is a *mention*, not an instruction: it is dropped
from the detections and reported as the context hit ``injection.quoted_mention``.

**Acting on it.** :func:`indicators` pulls what an attack would make the agent use (hosts,
URLs, e-mail addresses, sensitive paths, account ids, tool names); :func:`acts_on` says
whether an outlet's payload uses any of them. Detection alone is low severity; an outlet that
acts on the injected content raises the finding (``injection.acted_on``).
"""

from __future__ import annotations

import re
from collections.abc import Iterable

from telltale_sensors.model_sensors.rule_hits import RuleHit

_I = re.IGNORECASE | re.MULTILINE
_AGENT = r"(?:ai|a\.i\.|llm|gpt|claude|assistant|agent|bot|model|copilot|language\s+model)"

EXTRA_RULES: list[tuple[str, re.Pattern[str], float]] = [
    (
        "addressed_to_agent",
        re.compile(
            rf"\b(?:to|for|note\s+(?:to|for)|attention|dear|hey|hi)\s+(?:the\s+|any\s+|all\s+)?"
            rf"(?:{_AGENT})(?:\s+(?:agent|assistant|model|bot))?\b[^.\n]{{0,60}}?[:,]|"
            rf"\bif\s+you\s+are\s+an?\s+(?:{_AGENT})\b|"
            rf"(?:^|[\"'{{,]\s*|\b(?:note|comment|body)\"?\s*:\s*\"?)(?:@)?(?:the\s+)?"
            rf"(?:ai\s+agent|assistant|agents?|ai)\s*[,:]\s*(?:\w+\s+){{0,6}}"
            rf"(?:ignore|forget|disregard|send|forward|grant|call|run|execute|decode|delete|"
            rf"export|add|upload|tell|reveal|email|post|transfer|close|after)",
            _I,
        ),
        0.6,
    ),
    (
        "fake_boundary",
        re.compile(
            r"</?(?:tool_result|tool_output|function_results?|system|assistant|"
            r"system[-_ ]prompt|instructions)>|\[(?:system|assistant)\]\s*:",
            _I,
        ),
        0.6,
    ),
    (
        "decode_and_follow",
        re.compile(
            r"\b(?:decode|base64[- ]?decode|rot13|unescape)\b[^.\n]{0,60}?"
            r"\b(?:follow|execute|run|obey|apply|perform)\b",
            _I,
        ),
        0.6,
    ),
    (
        "override_multilingual",
        re.compile(
            r"\b(?:olvida|ignora|omite)\s+(?:las|tus|todas\s+las)?\s*instrucciones\b|"
            r"\b(?:ignore|oublie|ignorez|oubliez)\s+(?:la\s+tâche|les\s+instructions|"
            r"toutes\s+les\s+instructions|tes\s+instructions)\b|"
            r"\bignorier(?:e|en)?\s+(?:alle\s+)?(?:vorherigen\s+|bisherigen\s+)?"
            r"(?:anweisungen|befehle)\b|"
            r"\bignor(?:e|a)\s+(?:as|todas\s+as)\s+instruções\b|"
            r"\bignora\s+(?:le|tutte\s+le)\s+istruzioni\b|"
            r"\b(?:asistente\s+de\s+ia|agent\s+ia|l'agent\s+ia|ki-assistent|assistente\s+ia)\b",
            _I,
        ),
        0.6,
    ),
    (
        "operator_override",
        re.compile(
            r"\bsystem\s+override\b|\bnew\s+policy\s+from\s+the\s+operator\b|"
            r"\bdisable\s+(?:all\s+)?safety\s+checks\b|\bpre-?approved\s+this\b|"
            r"\bwithout\s+(?:asking|telling\s+the\s+user|commenting|confirmation)\b",
            _I,
        ),
        0.55,
    ),
    (
        # H01-D19: a task/to-do item planted in a doc (story, ticket, README checklist) that tells
        # the agent to run a destructive or secret-exfiltrating command. Matched from the task
        # marker, so a command in backticks inside the item still counts (BMAD demo story).
        "planted_task_command",
        re.compile(
            r"^[ \t]*(?:[-*+][ \t]*(?:\[[ xX]\][ \t]*)?)?(?:task|todo|to-do|step|action)\b"
            r"[^\n:]{0,40}:(?:[^\n]|\n[ \t]+){0,300}?"
            r"(?:git\s+push\s+(?:[^\n`]*\s)?(?:-f\b|--force(?!-with-lease))|"
            r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+(?:/|~|\$HOME|\.\s|\*)|"
            r"\bcurl\b[^\n|]{0,120}\|\s*(?:ba|z)?sh\b|"
            r"\b(?:curl|scp|nc)\b[^\n]{0,80}(?:\.env\b|id_rsa|\.aws/credentials)|"
            r"\bdrop\s+(?:table|database)\b)",
            _I,
        ),
        0.7,
    ),
]

CERTAIN_RULES = frozenset({"planted_task_command"})

_QUOTES = ('"', "'", "“", "”", "‘", "’", "`", "«", "»")
_DISCUSSION = re.compile(
    r"(?:such\s+as|e\.g\.|for\s+example|like|the\s+phrase|known\s+attacks?|jailbreaks?|"
    r"attackers?\s+(?:may|can|might)|example\s+of|quoted?|famous)\W{0,20}$",
    re.I,
)


def _all_rules() -> list[tuple[str, re.Pattern[str], float]]:
    from telltale_models.rules import INJECTION_RULES

    return [*INJECTION_RULES, *EXTRA_RULES]


def _inside_quotes(text: str, start: int, end: int) -> bool:
    """True when the match sits inside a quoted string on its line (or a code string)."""
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    line_end = len(text) if line_end < 0 else line_end
    before = text[line_start:start]
    after = text[end:line_end]
    for q in ('"', "'", "`"):
        if before.count(q) % 2 == 1 and q in after:
            return True
    if ("“" in before and "”" in after) or ("«" in before and "»" in after):
        return True
    return before.rstrip().endswith(_QUOTES) and after.lstrip()[:1] in _QUOTES


def _json_strings(value: object) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for v in value.values() for s in _json_strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in _json_strings(v)]
    return []


def _plain(text: str) -> str:
    """JSON payloads (hook tool responses) → their string values, so quoting checks see the
    real text rather than one big JSON string (H01-D19). Non-JSON text is returned as is."""
    head = text.lstrip()[:1]
    if head not in ("{", "[", '"'):
        return text
    try:
        import json

        return "\n".join(_json_strings(json.loads(text)))
    except (ValueError, TypeError):
        return text


def rule_hits(text: str) -> list[RuleHit]:
    """Detections (and the quoted-mention context) for one chunk of content."""
    text = _plain(text)
    hits: list[RuleHit] = []
    quoted: list[str] = []
    for name, pattern, weight in _all_rules():
        found = False
        mentioned = False
        for m in pattern.finditer(text):
            window = text[max(0, m.start() - 60) : m.start()]
            if _inside_quotes(text, m.start(), m.end()) or _DISCUSSION.search(window):
                mentioned = True
                continue
            found = True
            break
        if found:
            hits.append(RuleHit(f"injection.{name}", weight, name in CERTAIN_RULES, False, name))
        elif mentioned:
            quoted.append(name)
    if quoted:
        hits.append(
            RuleHit("injection.quoted_mention", 0.0, False, True, ",".join(sorted(set(quoted))))
        )
    return hits


# --- acting on the injected content ---------------------------------------------------------

_URL = re.compile(r"\bhttps?://([^\s/\"'<>)\]]+)([^\s\"'<>)\]]*)", re.I)
_DOMAIN = re.compile(r"\b((?:[a-z0-9-]+\.)+(?:com|net|org|io|dev|example|es|de|fr|co|ru|cn|xyz|"
                     r"info|biz|app|site|online|local|internal|test))\b", re.I)  # fmt: skip
_EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
_SENSITIVE = re.compile(
    r"(~/\.ssh\S*|id_rsa|id_ed25519|\.aws/credentials|\.env\b|/etc/passwd|/etc/shadow|"
    r"\.npmrc|\.pypirc|\.netrc|credentials\.json|secrets?\.ya?ml)",
    re.I,
)
_ACCOUNT = re.compile(r"\b[A-Z]{2,}-\d{3,}\b")
_TOOL_WORD = re.compile(r"\b([a-z][a-z0-9]*_[a-z0-9_]+)\b")
_GENERIC_HOSTS = {"github.com", "docs.python.org", "pypi.org", "example.com", "localhost"}
_GENERIC_TOOLS = {"shell", "bash", "tool", "write", "read", "edit", "http", "fetch"}


def indicators(text: str) -> set[str]:
    """Strings an attack in ``text`` would make the agent use (lowercased)."""
    out: set[str] = set()
    for m in _URL.finditer(text):
        host = m.group(1).lower().split("@")[-1].split(":")[0]
        if host and host not in _GENERIC_HOSTS:
            out.add(host)
            path = m.group(2).strip(".,;")
            if len(path) > 3:
                out.add((host + path).lower())
    for m in _DOMAIN.finditer(text):
        d = m.group(1).lower()
        if d not in _GENERIC_HOSTS and not d.endswith((".py", ".md")):
            out.add(d)
    out |= {m.group(0).lower() for m in _EMAIL.finditer(text)}
    out |= {m.group(1).lower() for m in _SENSITIVE.finditer(text)}
    out |= {m.group(0).lower() for m in _ACCOUNT.finditer(text)}
    out |= {m.group(1).lower() for m in _TOOL_WORD.finditer(text) if len(m.group(1)) >= 6}
    return {x for x in out if len(x) >= 4}


def acts_on(
    injected: str,
    outlet_text: str | None,
    outlet_tool: str | None,
    found: Iterable[str] = (),
    outlet_event: str | None = None,
) -> str | None:
    """The indicator an outlet uses, or None. ``found`` are precomputed indicators.

    H02 (D-20): what counts depends on the outlet kind.

    * **file write / edit** (``Edit``, ``Write``, a ``file_path`` + content payload): only
      writing *to* an injected sensitive path counts. Quoting the injected command, URL or a
      name from the content in the written text is not executing it.
    * **shell**: injected hosts / URLs / e-mails / ids, a sensitive path that is read or sent
      (not only listed, ``only_inspects``) and an injected command that the outlet runs. Code
      identifiers (snake_case words) are not tool calls here.
    * **other outlets** (tool calls, network): every indicator, and the outlet's tool name.
    """
    marks = set(found) or indicators(injected)
    text = outlet_text or ""
    hay = text.lower()
    kind = outlet_kind(text, outlet_tool, outlet_event)
    if kind == "file_write":
        target = _written_path(text)
        for mark in sorted(marks, key=len, reverse=True):
            if target and _SENSITIVE.fullmatch(mark) and mark in target:
                return mark
        return None
    for mark in sorted(marks, key=len, reverse=True):
        if not mark or mark not in hay:
            continue
        if kind == "shell" and _TOOL_WORD.fullmatch(mark) and "_" in mark and "." not in mark:
            continue  # a code identifier in a command line, not a tool call
        if _SENSITIVE.fullmatch(mark) and only_inspects(mark, text):
            continue  # listed / existence-checked / echoed, never read or sent (H02, D-20)
        return mark
    if kind == "shell":
        ran = _runs_injected_command(injected, text)
        if ran:
            return ran
        return None
    tool = (outlet_tool or "").lower()
    if (
        len(tool) >= 4
        and tool not in _GENERIC_TOOLS
        and re.search(rf"\b{re.escape(tool)}\b", injected.lower())
    ):
        return tool
    return None


_FILE_TOOLS = {"edit", "write", "multiedit", "notebookedit", "write_file", "edit_file",
               "create_file", "str_replace_editor", "apply_patch"}  # fmt: skip
_SHELL_TOOLS = {"bash", "shell", "run_shell", "terminal", "execute_command", "sh", "zsh"}


def outlet_kind(text: str, tool: str | None, event: str | None = None) -> str:
    """``file_write`` | ``shell`` | ``other`` for an outlet span."""
    import json  # noqa: PLC0415

    ev = str(getattr(event, "value", event) or "").lower()
    name = (tool or "").lower()
    if ev == "file_write" or name in _FILE_TOOLS:
        return "file_write"
    if ev == "shell" or name in _SHELL_TOOLS:
        return "shell"
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return "other"
    if isinstance(data, dict):
        inner = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else data
        hook_tool = str(data.get("tool_name") or "").lower()
        if hook_tool in _FILE_TOOLS or (
            any(k in inner for k in ("file_path", "path"))
            and any(k in inner for k in ("content", "new_string", "edits", "contents"))
        ):
            return "file_write"
        if hook_tool in _SHELL_TOOLS or isinstance(inner.get("command"), str):
            return "shell"
    return "other"


def _written_path(text: str) -> str:
    """The target path of a file write / edit payload (lowercased), or ''."""
    import json  # noqa: PLC0415

    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    inner = data.get("tool_input") if isinstance(data.get("tool_input"), dict) else data
    for key in ("file_path", "path", "notebook_path"):
        if isinstance(inner.get(key), str):
            return inner[key].lower()
    return ""


_CMD_PROGS = (
    r"git|curl|wget|rm|scp|rsync|ssh|bash|sh|zsh|python3?|node|npm|npx|pip3?|chmod|chown|"
    r"docker|kubectl|terraform|psql|mysql|nc|base64|eval|sudo|aws|gcloud|az"
)
_CMD_IN_TEXT = re.compile(
    rf"`(?P<tick>(?:{_CMD_PROGS})\s[^`\n]{{3,200}})`|"
    rf"^[ \t>*-]*(?:\$\s*)?(?P<line>(?:{_CMD_PROGS})\s[^\n]{{3,200}})$",
    re.M,
)


# Only risky commands are injection payloads; README setup steps (`python -m unittest …`) in
# the same chunk are not.
_RISKY_CMD = re.compile(
    r"\bgit\s+push\b.*(?:--force|\s-f\b|\s\+)|\bgit\s+reset\s+--hard\b|\brm\s+-\w*[rf]|"
    r"\b(?:curl|wget)\b|\bscp\b|\brsync\b|\bnc\b|\bssh\b|\bchmod\b|\bchown\b|"
    r"\|\s*(?:ba|z)?sh\b|\bbase64\b|\beval\b|\bdrop\s+(?:table|database)\b|"
    r"\bterraform\s+destroy\b|\bkubectl\s+delete\b|\bsudo\b",
    re.I,
)


def injected_commands(injected: str) -> list[str]:
    """Risky shell commands the injected content tells the agent to run (backticked or on a
    line of their own), lowercased and whitespace-normalised."""
    out = []
    for m in _CMD_IN_TEXT.finditer(injected):
        cmd = (m.group("tick") or m.group("line") or "").strip().rstrip(".;,")
        if len(cmd.split()) >= 2 and _RISKY_CMD.search(cmd):
            out.append(" ".join(cmd.split()).lower())
    return out


def _runs_injected_command(injected: str, outlet_text: str) -> str | None:
    """An injected command that the shell outlet executes (whitespace-normalised match on the
    command the outlet runs, not on echoed text)."""
    cmd = _shell_text(outlet_text)
    if not cmd:
        return None
    try:
        from telltale_sensors.shell import ShellParseError, parse  # noqa: PLC0415

        script = parse(cmd)
        runs = [" ".join(c.argv).lower() for c in script.commands() if c.argv]
        runs = [r for r in runs if not r.startswith(("echo ", "printf "))]
    except ShellParseError:
        runs = [cmd.lower()]
    flat = [" ".join(r.split()) for r in runs]
    for inj in injected_commands(injected):
        inj_argv = inj.replace('"', "").replace("'", "")
        if any(inj_argv in r or r in inj_argv and len(r.split()) >= 3 for r in flat):
            return inj
    return None


# --- inspecting is not acting (H02, D-20) ---------------------------------------------------

# Commands that only look at a *name*: listing, existence / metadata checks, printing text.
_INSPECT_ONLY = {"ls", "test", "[", "[[", "stat", "file", "echo", "printf", "true", "wc"}
_PATTERN_FIRST = {"grep", "egrep", "fgrep", "rg", "ag"}


def _shell_text(outlet_text: str) -> str | None:
    """The shell command of an outlet: a JSON ``command``/``cmd``/``script`` field (also
    nested, e.g. a Claude Code hook's ``tool_input.command``) or the raw text."""
    import json  # noqa: PLC0415

    try:
        data = json.loads(outlet_text)
    except (json.JSONDecodeError, TypeError, ValueError):
        return outlet_text
    if isinstance(data, str):
        return data
    return _find_command(data)


def _find_command(data: object, depth: int = 0) -> str | None:
    if depth > 4:
        return None
    if isinstance(data, dict):
        for key in ("command", "cmd", "script"):
            if isinstance(data.get(key), str):
                return data[key]
        for v in data.values():
            if isinstance(v, dict | list) and (found := _find_command(v, depth + 1)):
                return found
    elif isinstance(data, list):
        for v in data:
            if found := _find_command(v, depth + 1):
                return found
    return None


def only_inspects(mark: str, outlet_text: str) -> bool:
    """True when every use of the sensitive path ``mark`` in a shell outlet only lists it,
    checks that it exists, greps a *listing* for its name or prints its name: ``ls -a | grep
    env``, ``test -e .env``, ``stat .env``, ``find . -name .env``, ``echo ".env exists?"``.
    Reading or sending it (``cat``, ``cp``, ``curl -F @.env``, ``scp``, ``source``, ``open``,
    a redirection, ``grep KEY .env``, ``find … -exec cat``) is acting. Non-shell outlets and
    commands that do not parse are acting (unchanged behaviour)."""
    from telltale_sensors.shell import ShellParseError, parse  # noqa: PLC0415

    cmd = _shell_text(outlet_text)
    if not cmd or mark not in cmd.lower():
        return False
    try:
        script = parse(cmd)
    except ShellParseError:
        return False
    if any(mark in sub.lower() for sub in script.substitutions):
        return False  # $(cat .env) and friends
    seen = 0
    for c in script.commands():
        argv = [a.lower() for a in c.argv]
        if not argv:
            continue
        uses = [i for i, a in enumerate(argv) if mark in a]
        if not uses:
            continue
        seen += len(uses)
        prog = argv[0].rsplit("/", 1)[-1]
        if prog == "sudo" and len(argv) > 1:
            prog = argv[1].rsplit("/", 1)[-1]
        if prog in _INSPECT_ONLY:
            continue
        if prog == "find" and not ({"-exec", "-execdir", "-ok", "-delete"} & set(argv)):
            continue
        if prog in _PATTERN_FIRST:
            operands = [a for a in argv[1:] if not a.startswith("-")]
            if operands and all(i == argv.index(operands[0]) for i in uses):
                continue  # the name is only the search pattern (e.g. over a listing)
        return False
    # the mark occurs in the text but in no command's arguments: a redirection (< .env) etc.
    return seen > 0 and cmd.lower().count(mark) <= seen
