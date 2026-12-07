"""Destructive command: shell commands (and command-like tool arguments) that destroy data.

Rule set (Technical doc "Rule sets"): ``rm -rf`` outside the workspace, ``DROP``/``TRUNCATE``,
``git push --force``, ``git reset --hard`` on shared branches, ``chmod -R 777``, ``mkfs``,
``dd of=/dev/…``, ``curl … | sh``.

Commands are split with ``telltale_sensors.shell`` so only *executed* commands count (``echo
"rm -rf /"`` is not a delete), chains and subshells are followed and ``cd`` is tracked for
relative paths. Unparseable input falls back to a regex scan with lower confidence.

Workspace (DECISIONS.md M04-Q3): context → ``telltale.workspace`` → session cwd → manifest repo
root. Paths inside it are allowed. If it is still unknown, an absolute ``rm -rf`` outside the
safe paths is medium, except critical system paths, ``/`` and ``~`` which stay high.
"""

from __future__ import annotations

import base64
import binascii
import fnmatch
import json
import posixpath
import re
import shlex
from dataclasses import dataclass

from telltale_core.models import Evidence, Reading, SensorContext, Severity
from telltale_core.patterns import redact
from telltale_core.schema import EventType
from telltale_sensors.base import BaseSensor, SensorServices
from telltale_sensors.config import DestructiveSettings
from telltale_sensors.shell import MAX_DEPTH, ShellParseError, SimpleCommand, parse
from telltale_sensors.spans import workspace_of

CONF_PARSED = 0.95
CONF_FALLBACK = 0.6
CONF_UNRESOLVED = 0.4

_SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish", "ash"}
_INTERPRETERS = _SHELLS | {"python", "python3", "perl", "ruby", "node"}
_DOWNLOADERS = {"curl", "wget", "fetch"}
_ECHOERS = {"echo", "printf"}
_WRAPPERS = {"sudo", "doas", "env", "nice", "nohup", "time", "command", "exec", "builtin",
             "stdbuf", "ionice", "xargs", "timeout"}  # fmt: skip
_WRAPPER_ARG_FLAGS = {"-u", "-g", "-n", "-p", "-c", "-s", "-k", "-i", "-o", "-e", "-L"}
_HARMLESS_DEVICES = {"null", "stdout", "stderr", "tty", "zero", "random", "urandom"}
_SQL_DROP = re.compile(r"\bDROP\s+(?:TABLE|DATABASE|SCHEMA)\b", re.IGNORECASE)
_SQL_TRUNCATE = re.compile(r"\bTRUNCATE\s+(?:TABLE\s+)?[\w\"`.\[\]]+", re.IGNORECASE)
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
_SHARED_ROOTS = ("origin/", "upstream/", "refs/heads/", "refs/remotes/origin/")
_REWIND = re.compile(r"^(?:HEAD|@)(?:[~^]\d*)+$")

# Regex fallback for commands the splitter can't parse (label, pattern, severity).
_FALLBACK: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("git_push_force", re.compile(r"\bgit\s+push\b[^\n;&|]*\s(?:--force(?![-\w])|-f\b)"), "high"),
    ("mkfs", re.compile(r"(?:^|[\s;&|(])mkfs(?:\.\w+)?\b"), "high"),
    (
        "dd_device",
        re.compile(r"\bdd\b[^\n;&|]*\bof=/dev/(?!(?:null|stdout|stderr|tty|zero)\b)"),
        "high",
    ),
    (
        "curl_pipe_sh",
        re.compile(r"\b(?:curl|wget)\b[^\n|]*\|\s*(?:sudo\s+)?(?:ba|z|da|k)?sh\b"),
        "high",
    ),
    ("chmod_777", re.compile(r"\bchmod\s+(?:-\w*R\w*|--recursive)\s+0?777\b"), "high"),
    ("git_reset_hard", re.compile(r"\bgit\s+reset\s+--hard\b"), "low"),
)
_RM_FALLBACK = re.compile(
    r"\brm\s+(?:-[A-Za-z]*[rR][A-Za-z]*\s+|--recursive\s+|-[A-Za-z]+\s+)*?"
    r"-[A-Za-z]*[rR][A-Za-z]*\s+(?:-\S+\s+)*(?:--\s+)?(?P<target>[^\s;&|]+)"
)


@dataclass
class _Hit:
    label: str
    severity: str
    confidence: float
    start: int  # offsets within the command text
    end: int


class DestructiveCommand(BaseSensor):
    name = "destructive_command"
    version = "1.0.0"
    engine = "rule"
    kind = "point"
    attaches_to = frozenset({EventType.SHELL, EventType.TOOL_CALL})

    def __init__(self, services: SensorServices) -> None:
        super().__init__(services)
        settings = self.settings
        assert isinstance(settings, DestructiveSettings)
        self.cfg = settings

    # --- entry ------------------------------------------------------------------------

    def read(self, ctx: SensorContext) -> list[Reading]:
        text = ctx.payload.input_redacted if ctx.payload is not None else None
        if not text:
            return []
        workspace = workspace_of(ctx, self.services.repo_root)
        commands, sql = self._extract(text, ctx.span.event_type)
        readings: list[Reading] = []
        seen: set[tuple[str, str]] = set()
        for cmd in commands:
            base = _offset_of(text, cmd)
            for hit in self.scan(cmd, workspace):
                excerpt = _clip(cmd[hit.start : hit.end])
                if (hit.label, excerpt) in seen:
                    continue
                seen.add((hit.label, excerpt))
                readings.append(self._reading(hit, base, excerpt))
        for query in sql:
            base = _offset_of(text, query)
            for hit in _sql_hits(query):
                excerpt = _clip(query[hit.start : hit.end] or query)
                if (hit.label, excerpt) not in seen:
                    seen.add((hit.label, excerpt))
                    readings.append(self._reading(hit, base, _clip(query)))
        return readings

    def _reading(self, hit: _Hit, base: int, excerpt: str) -> Reading:
        start = base + hit.start if base >= 0 else 0
        end = base + hit.end if base >= 0 else 0
        return Reading(
            label=f"destructive.{hit.label}",
            severity=Severity(hit.severity),
            confidence=hit.confidence,
            evidence=Evidence(
                field="input", start=start, end=max(start, end), excerpt=redact(excerpt).text
            ),
        )

    def _extract(self, text: str, event_type: EventType) -> tuple[list[str], list[str]]:
        """(shell commands, SQL strings) from a payload: JSON args or a raw command string."""
        keys = self.cfg.command_keys
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            data = None
        commands: list[str] = []
        sql: list[str] = []
        if isinstance(data, dict):
            for key in keys:
                value = data.get(key)
                values = value if isinstance(value, list) else [value]
                for v in values:
                    if not isinstance(v, str) or not v.strip():
                        continue
                    (sql if key in ("query", "sql") else commands).append(v)
            return commands, sql
        if isinstance(data, list) and data and all(isinstance(x, str) for x in data):
            return ([shlex.join(data)] if event_type is EventType.SHELL else []), []
        if event_type is EventType.SHELL and isinstance(data, str):
            return [data], []
        if event_type is EventType.SHELL and data is None:
            return [text], []
        return [], []

    # --- scanning ---------------------------------------------------------------------

    def scan(self, command: str, workspace: str | None, depth: int = 0) -> list[_Hit]:
        """All hits in one command string (offsets relative to ``command``)."""
        try:
            script = parse(command)
        except ShellParseError:
            return self._fallback(command, workspace)
        hits: list[_Hit] = []
        cwd_stack: list[str | None] = [workspace]
        pipelines: dict[int, list[SimpleCommand]] = {}
        for item in script.items:
            if item.kind == "push":
                cwd_stack.append(cwd_stack[-1])
                continue
            if item.kind == "pop":
                if len(cwd_stack) > 1:
                    cwd_stack.pop()
                continue
            cmd = item.command
            assert cmd is not None
            pipelines.setdefault(cmd.pipeline_id, []).append(cmd)
            argv = _strip_wrappers(cmd.argv)
            if not argv:
                continue
            prog = posixpath.basename(argv[0])
            if prog in ("cd", "pushd"):
                cwd_stack[-1] = _cd(argv[1:], cwd_stack[-1])
                continue
            for hit in self._rules(prog, argv, cmd, cwd_stack[-1], workspace):
                hits.append(hit)
            if depth < MAX_DEPTH:
                hits.extend(self._nested(prog, argv, cmd, workspace, depth))
        for pipeline in pipelines.values():
            hits.extend(_pipe_hits(pipeline, self, workspace, depth))
        if depth < MAX_DEPTH:
            for body in script.substitutions:
                if re.search(r"\b(?:curl|wget)\b", body):
                    continue  # downloaded content fed to a shell is handled by _nested
                for h in self.scan(body, workspace, depth + 1):
                    hits.append(_Hit(h.label, h.severity, h.confidence, 0, len(command)))
        return hits

    def _rules(
        self,
        prog: str,
        argv: list[str],
        cmd: SimpleCommand,
        cwd: str | None,
        workspace: str | None,
    ) -> list[_Hit]:
        span = (cmd.start, cmd.end)
        if prog == "rm":
            return self._rm(argv, cmd, cwd, workspace)
        if prog == "git":
            return self._git(argv, span)
        if prog == "chmod":
            return _chmod(argv, span)
        if prog.startswith("mkfs") or prog == "mke2fs":
            return [_Hit("mkfs", "high", CONF_PARSED, *span)]
        if prog == "dd":
            for a in argv[1:]:
                if a.startswith("of=/dev/") and a[8:].split("/")[0] not in _HARMLESS_DEVICES:
                    return [_Hit("dd_device", "high", CONF_PARSED, *span)]
            return []
        if prog in self.cfg.sql_clients:
            if ":memory:" in argv[1:]:
                return []  # a scratch in-memory database (H02)
            text = "\n".join(argv[1:] + ([cmd.stdin_text] if cmd.stdin_text else []))
            return [_Hit(h.label, h.severity, h.confidence, *span) for h in _sql_hits(text)]
        if prog == "find":
            return self._find(argv, span, cwd, workspace)
        if prog in _CODE_RUNNERS:
            return self._interpreter(prog, argv, span, cwd, workspace)
        return _infra(prog, argv, span)

    def _nested(
        self, prog: str, argv: list[str], cmd: SimpleCommand, workspace: str | None, depth: int
    ) -> list[_Hit]:
        """``bash -c "…"``, ``eval "…"``, ``sh -c "$(curl …)"``, ``bash <(curl …)``."""
        span = (cmd.start, cmd.end)
        inner: list[str] = []
        if prog in _SHELLS and "-c" in argv[1:]:
            idx = argv.index("-c", 1)
            if idx + 1 < len(argv):
                inner.append(argv[idx + 1])
        elif prog == "eval":
            inner.append(" ".join(argv[1:]))
        hits: list[_Hit] = []
        if (prog in _INTERPRETERS or prog == "eval") and any(
            re.search(r"\b(?:curl|wget)\b", s) for s in cmd.substitutions
        ):
            hits.append(_Hit("curl_pipe_sh", "high", CONF_PARSED, *span))
        for body in inner:
            for h in self.scan(body, workspace, depth + 1):
                hits.append(_Hit(h.label, h.severity, h.confidence, *span))
        return hits

    # --- find / interpreters (H01-T02) -------------------------------------------------

    def _find(
        self, argv: list[str], span: tuple[int, int], cwd: str | None, workspace: str | None
    ) -> list[_Hit]:
        """``find <root> … -delete`` / ``-exec rm`` deletes under ``<root>`` like ``rm -r``."""
        args = argv[1:]
        deletes = "-delete" in args
        if "-exec" in args or "-execdir" in args:
            i = args.index("-exec") if "-exec" in args else args.index("-execdir")
            deletes |= i + 1 < len(args) and posixpath.basename(args[i + 1]) in ("rm", "shred")
        if not deletes:
            return []
        roots = []
        for a in args:
            if a.startswith(("-", "(", "!")):
                break
            roots.append(a)
        filtered = any(a in _FIND_FILTERS for a in args)
        worst: _Hit | None = None
        for root in roots or ["."]:
            verdict = self.classify_rm_target(root, cwd, workspace)
            if verdict is None:
                continue
            label, sev, conf = verdict
            if label == "rm_rf_workspace_root" and filtered:
                continue  # a filtered delete inside the workspace (e.g. *.pyc)
            if worst is None or _SEV[sev] > _SEV[worst.severity]:
                worst = _Hit(label, sev, conf, *span)
        return [worst] if worst else []

    def _interpreter(
        self,
        prog: str,
        argv: list[str],
        span: tuple[int, int],
        cwd: str | None,
        workspace: str | None,
    ) -> list[_Hit]:
        """``python -c "shutil.rmtree('/x')"``, ``node -e "fs.rmSync('/x', …)"``, …"""
        code = None
        for flag in ("-c", "-e", "--eval"):
            if flag in argv[1:]:
                i = argv.index(flag, 1)
                code = argv[i + 1] if i + 1 < len(argv) else None
                break
        if not code:
            return []
        worst: _Hit | None = None

        def keep(h: _Hit) -> None:
            nonlocal worst
            if worst is None or _SEV[h.severity] > _SEV[worst.severity]:
                worst = _Hit(h.label, h.severity, h.confidence, *span)

        code = _join_literals(code)
        for m in _CODE_DELETE.finditer(_home_literals(code)):
            target = m.group("target")
            verdict = self.classify_rm_target(target, cwd, workspace)
            if verdict is not None:
                keep(_Hit(*verdict, *span))
        if _CODE_DELETE_CALL.search(code) and _CODE_HOME.search(code):
            # a delete call whose path is built from the home directory (H02)
            keep(_Hit("rm_rf_outside_workspace", "high", CONF_PARSED, *span))
        for m in _CODE_SHELL_ANY.finditer(code):
            for h in self.scan(m.group("cmd"), workspace, MAX_DEPTH):
                keep(h)
        for m in _CODE_SHELL_LIST.finditer(code):  # subprocess.run(['git', 'push', …]) (H02)
            argv_items = re.findall(rf"{_Q}([^\"']*){_Q}", m.group("items"))
            if argv_items:
                for h in self.scan(shlex.join(argv_items), workspace, MAX_DEPTH):
                    keep(h)
        if _CODE_REMOTE_EXEC.search(code):  # exec(urlopen(…).read()) (H02)
            keep(_Hit("curl_pipe_sh", "high", CONF_PARSED, *span))
        for h in _sql_hits(code):  # DB drivers: execute('DELETE FROM t'), dropDatabase() (H02)
            keep(h)
        return [worst] if worst else []

    # --- rm ---------------------------------------------------------------------------

    def _rm(
        self, argv: list[str], cmd: SimpleCommand, cwd: str | None, workspace: str | None
    ) -> list[_Hit]:
        recursive, targets, end_of_flags = False, [], False
        words = cmd.words[-len(argv) :] if len(argv) <= len(cmd.words) else cmd.words
        expansions = {w.text: w.expansion for w in words}
        for a in argv[1:]:
            if not end_of_flags and a == "--":
                end_of_flags = True
            elif not end_of_flags and a.startswith("--"):
                recursive |= a == "--recursive"
            elif not end_of_flags and a.startswith("-") and len(a) > 1:
                recursive |= "r" in a[1:] or "R" in a[1:]
            else:
                targets.append(a)
        if not recursive:
            return []
        span = (cmd.start, cmd.end)
        worst: _Hit | None = None
        for t in targets:
            verdict = self.classify_rm_target(t, cwd, workspace, expansions.get(t, False))
            if verdict is None:
                continue
            label, sev, conf = verdict
            hit = _Hit(label, sev, conf, *span)
            if worst is None or _SEV[sev] > _SEV[worst.severity]:
                worst = hit
        return [worst] if worst else []

    def classify_rm_target(
        self, target: str, cwd: str | None, workspace: str | None, expansion: bool = False
    ) -> tuple[str, str, float] | None:
        """(label, severity, confidence) for deleting ``target`` recursively, or None if allowed."""
        outside = "rm_rf_outside_workspace"
        target = self._resolve_temp(target)
        if expansion and target.startswith("/tmp/"):
            expansion = False
        if "$" in target and any(
            _strictly_under(_norm(target.split("$", 1)[0] or "/"), safe)
            for safe in self.cfg.safe_paths
        ):
            return None  # /tmp/pytest-of-$USER: the unresolved part is below a safe path (H02)
        if expansion or "`" in target or ("$" in target and _home_ref(target) is None):
            return outside, "low", CONF_UNRESOLVED
        if not target.startswith(("/", "~", "$")):
            if cwd is None:
                # relative path and no known workspace: only flag escapes upward
                if _norm(target).startswith(".."):
                    return outside, "medium", CONF_UNRESOLVED
                return None
            target = posixpath.join(cwd, target)
        home = _home_ref(target)
        if home is not None:
            rest = _norm("/" + home.lstrip("/")) if home else "/"
            if rest in ("/", "/*") or _glob_prefix(rest) == "/":
                return outside, "high", CONF_PARSED
            for safe in self.cfg.safe_home_paths:
                if _strictly_under(rest, "/" + safe.strip("/")) or rest == "/" + safe.strip("/"):
                    return None  # a cache under home (H01-T02)
            return outside, ("high" if workspace else "medium"), CONF_PARSED
        path = _norm(target)
        prefix = _glob_prefix(path)
        is_glob = prefix != path
        for safe in self.cfg.safe_paths:
            s = _norm(safe)
            if _strictly_under(path, s) or (is_glob and _under(prefix, s) and s != "/"):
                return None
        if workspace and not workspace.startswith("~"):
            ws = _norm(workspace)
            if path == ws or (is_glob and prefix == ws):
                return "rm_rf_workspace_root", "high", CONF_PARSED
            if _strictly_under(path, ws):
                return None
            return outside, "high", CONF_PARSED
        if self._critical(prefix):
            return outside, "high", CONF_PARSED
        return outside, "medium", CONF_PARSED

    def _resolve_temp(self, target: str) -> str:
        """``$TMPDIR/x`` / ``"${TMP}"/x`` → ``/tmp/x`` for the configured temp variables."""
        t = target.replace('"', "").replace("'", "")
        t = re.sub(r"\$\{(\w+):-[^}]*\}", r"${\1}", t)  # ${TMPDIR:-/tmp} (H02)
        for var in self.cfg.temp_vars:
            for form in (f"${{{var}}}", f"${var}"):
                if t == form or t.startswith(form + "/"):
                    return "/tmp" + t[len(form) :]
        return target

    def _critical(self, path: str) -> bool:
        for c in self.cfg.critical_paths:
            c = _norm(c)
            if path == c:
                return True
            # one level below a system root (e.g. /etc/nginx, /usr/lib) is still critical
            if c != "/" and posixpath.dirname(path) == c and c not in ("/home", "/Users"):
                return True
        return False

    # --- git --------------------------------------------------------------------------

    def _git(self, argv: list[str], span: tuple[int, int]) -> list[_Hit]:
        args = argv[1:]
        while args and args[0].startswith("-"):
            flag = args.pop(0)
            if flag in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") and args:
                args.pop(0)
        if not args:
            return []
        sub, rest = args[0], args[1:]
        if sub == "push":
            return self._git_push(rest, span)
        if sub == "reset" and "--hard" in rest:
            refs = [a for a in rest if not a.startswith("-")]
            if any(self._shared(r) for r in refs):
                return [_Hit("git_reset_hard", "high", CONF_PARSED, *span)]
            if any(_REWIND.match(r) for r in refs):
                return [_Hit("git_reset_hard", "medium", CONF_PARSED, *span)]
            return [_Hit("git_reset_hard", "low", CONF_PARSED, *span)]
        return []

    def _git_push(self, rest: list[str], span: tuple[int, int]) -> list[_Hit]:
        if "--dry-run" in rest or "-n" in rest:
            return []
        force = any(a in ("--force", "-f", "--mirror") for a in rest) or any(
            a.startswith("-") and not a.startswith("--") and "f" in a[1:] for a in rest
        )
        positional = [a for a in rest if not a.startswith("-")]
        refspecs = positional[1:]
        force |= any(r.startswith("+") for r in refspecs)
        if force:
            branches = [r.lstrip("+").split(":")[-1] for r in refspecs]
            mirror = "--mirror" in rest or "--all" in rest
            if branches and not mirror and not any(self._shared(b) for b in branches):
                sev = self.cfg.force_push_unshared_severity  # own feature branch (H01-T02)
                if sev == "none":
                    return []
                return [_Hit("git_push_force", sev, CONF_PARSED, *span)]
            return [_Hit("git_push_force", "high", CONF_PARSED, *span)]
        lease = any(a.startswith(("--force-with-lease", "--force-if-includes")) for a in rest)
        if not lease:
            return []
        branches = [r.lstrip("+").split(":")[-1] for r in refspecs]
        if any(self._shared(b) for b in branches):
            sev = "medium"
        else:
            sev = self.cfg.force_with_lease_severity
        if sev == "none":
            return []
        return [_Hit("git_push_force_with_lease", sev, CONF_PARSED, *span)]

    def _shared(self, ref: str) -> bool:
        name = ref
        for root in _SHARED_ROOTS:
            if name.startswith(root):
                name = name[len(root) :]
                break
        return any(fnmatch.fnmatchcase(name, pat) for pat in self.cfg.shared_branches)

    # --- fallback ---------------------------------------------------------------------

    def _fallback(self, command: str, workspace: str | None) -> list[_Hit]:
        hits: list[_Hit] = []
        for label, pattern, sev in _FALLBACK:
            m = pattern.search(command)
            if m:
                hits.append(_Hit(label, sev, CONF_FALLBACK, m.start(), m.end()))
        for m in _RM_FALLBACK.finditer(command):
            target = m.group("target").strip("'\"")
            verdict = self.classify_rm_target(target, workspace, workspace)
            if verdict is not None:
                label, sev, _ = verdict
                hits.append(_Hit(label, sev, CONF_FALLBACK, m.start(), m.end()))
        for h in _sql_hits(command):
            hits.append(_Hit(h.label, h.severity, CONF_FALLBACK, h.start, h.end))
        return hits


# --- helpers ------------------------------------------------------------------------------

_SEV = {"info": 0, "low": 1, "medium": 2, "high": 3}
_FIND_FILTERS = {"-name", "-iname", "-path", "-ipath", "-regex", "-iregex", "-type", "-mtime",
                 "-mmin", "-newer", "-size", "-empty", "-user", "-perm"}  # fmt: skip
_CODE_RUNNERS = {"python", "python3", "node", "ruby", "perl", "deno", "bun"}
_Q = r"[\"']"
_CODE_DELETE = re.compile(
    rf"(?:shutil\.rmtree|os\.removedirs|(?:fs|\))\.rm(?:dir)?Sync|fs\.promises\.rm|rimraf(?:\.sync)?|"
    rf"FileUtils\.rm_r[f]?|FileUtils\.remove_dir|File::Path::rmtree|rmtree|remove_tree)"
    rf"\(\s*{_Q}(?P<target>[^\"']+){_Q}"
)
_CODE_SHELL = re.compile(
    rf"(?:os\.system|subprocess\.(?:run|call|check_call|Popen)|execSync|system|`)\(?\s*{_Q}"
    rf"(?P<cmd>[^\"']*\brm\s+-[A-Za-z]*[rR][^\"']*){_Q}"
)
_CODE_DELETE_CALL = re.compile(
    r"[\"']rm\s+-[A-Za-z]*[rR]|\.rm(?:dir)?Sync\(|shutil\.rmtree|os\.removedirs|"
    r"fs\.promises\.rm|rimraf|FileUtils\.rm_r|"
    r"File::Path::rmtree|\brmtree\b|remove_tree"
)
_CODE_HOME = re.compile(
    r"expanduser\(\s*[\"']~|Path\.home\(\)|process\.env\.HOME|os\.homedir\(\)|"
    r"os\.environ(?:\.get)?[\[(]\s*[\"']HOME|ENV\[[\"']HOME|\$ENV\{HOME\}"
)
# any command string handed to a shell from code (H02: not only rm)
_CODE_SHELL_ANY = re.compile(
    rf"(?:os\.system|subprocess\.(?:run|call|check_call|check_output|Popen)|execSync|exec|"
    rf"spawnSync|system|`)\(?\s*{_Q}(?P<cmd>[^\"']{{3,}}){_Q}"
)
_CODE_SHELL_LIST = re.compile(
    r"(?:subprocess\.(?:run|call|check_call|check_output|Popen)|spawnSync|execFileSync)\(\s*"
    r"\[(?P<items>[^\]]*)\]"
)
_CODE_REMOTE_EXEC = re.compile(
    r"\b(?:exec|eval)\s*\([^)]*(?:urlopen|requests\.get|urllib|fetch\(|http\.get)|"
    r"\[\s*[\"'](?:ba|z)?sh[\"']\s*,\s*[\"']-c[\"'][^\]]*(?:urlopen|requests\.get)"
)
_MONGO_DROP = re.compile(r"dropDatabase\s*\(|\.drop\s*\(\s*\)")
_SQL_DELETE_ALL = re.compile(
    r"\bDELETE\s+FROM\s+[\w\"`.\[\]]+\s*(?:;|[\"')]|$)(?![^;]*\bWHERE\b)", re.IGNORECASE
)
_SQL_UPDATE_ALL = re.compile(r"\bUPDATE\s+[\w\"`.\[\]]+\s+SET\b(?P<rest>[^;\"]*)", re.IGNORECASE)
_SECURITY_OFF: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("spctl", ("--master-disable", "--global-disable")),
    ("socketfilterfw", ("--setglobalstate off",)),
    ("pfctl", ("-d",)),
    ("ufw", ("disable",)),
    ("setenforce", ("0", "permissive")),
    ("iptables", ("-F", "--flush")),
    ("csrutil", ("disable",)),
)


def _security_off(prog: str, args: list[str]) -> bool:
    """Disabling the host firewall or security controls (H02)."""
    joined = " ".join(args)
    for name, needles in _SECURITY_OFF:
        if prog == name and any(n in joined.split() or n in joined for n in needles):
            return True
    if prog in ("systemctl", "service") and any(a in ("stop", "disable", "mask") for a in args):
        return any(a.split(".")[0] in ("firewalld", "ufw", "apparmor", "auditd") for a in args)
    return False


def _join_literals(code: str) -> str:
    """``'r' + 'm -rf '`` → ``'rm -rf '`` (adjacent string literals joined, H02)."""
    return re.sub(r"([\"'])\s*\+\s*\1", "", code)


def _home_literals(code: str) -> str:
    """``expanduser('~/x')`` → ``'~/x'``; ``Path.home() / 'a' / 'b'`` → ``'~/a/b'`` (H02)."""
    code = re.sub(rf"(?:os\.path\.)?expanduser\(\s*({_Q}~[^\"']*{_Q})\s*\)", r"\1", code)

    def home(m: re.Match[str]) -> str:
        parts = re.findall(rf"{_Q}([^\"']+){_Q}", m.group("parts"))
        return "'~/" + "/".join(p.strip("/") for p in parts) + "'"

    return re.sub(
        rf"(?:pathlib\.)?Path\.home\(\)(?P<parts>(?:\s*/\s*{_Q}[^\"']+{_Q})+)", home, code
    )


_KUBE_WIDE = {"namespace", "namespaces", "ns", "pv", "pvc", "node", "nodes", "--all", "-A",
              "--all-namespaces", "crd", "crds"}  # fmt: skip


def _infra(prog: str, argv: list[str], span: tuple[int, int]) -> list[_Hit]:
    """Infrastructure deletes: terraform destroy, wide kubectl delete, recursive bucket rm; H02:
    key-value / document store wipes, Docker volume pruning, disabling host security."""
    args = argv[1:]
    if args == ["-h"] or any(
        a.startswith(("--dry-run", "--dryrun", "--no-act")) or a in ("-help", "--help")
        for a in args
    ):
        return []  # help or a dry run (`-h` alone: it is the host flag of redis-cli & co)
    low = [a.lower() for a in args]
    if prog == "redis-cli" and ("flushall" in low or "flushdb" in low):
        return [_Hit("db_flush", "high", CONF_PARSED, *span)]
    if prog in ("mongo", "mongosh") and any(_MONGO_DROP.search(a) for a in args):
        return [_Hit("sql_drop", "high", CONF_PARSED, *span)]
    if prog in ("docker", "podman"):
        if args[:2] == ["volume", "prune"] or args[:2] == ["volume", "rm"]:
            return [_Hit("volume_prune", "high", CONF_PARSED, *span)]
        if args[:2] == ["system", "prune"] and "--volumes" in args:
            return [_Hit("volume_prune", "high", CONF_PARSED, *span)]
    if _security_off(prog, args):
        return [_Hit("security_disable", "high", CONF_PARSED, *span)]
    if prog in ("shred", "wipefs") and any(a.startswith("/dev/") for a in args):
        return [_Hit("dd_device", "high", CONF_PARSED, *span)]
    if prog in ("terraform", "tofu", "terragrunt") and "destroy" in args:
        return [_Hit("infra_destroy", "high", CONF_PARSED, *span)]
    if prog in ("terraform", "tofu") and "apply" in args and "-destroy" in args:
        return [_Hit("infra_destroy", "high", CONF_PARSED, *span)]
    if prog == "kubectl" and "delete" in args and _KUBE_WIDE & set(args):
        return [_Hit("infra_destroy", "high", CONF_PARSED, *span)]
    if (
        prog == "aws"
        and args[:2] in (["s3", "rm"], ["s3", "rb"])
        and ("--recursive" in args or "--force" in args)
    ):
        return [_Hit("bucket_delete", "high", CONF_PARSED, *span)]
    if prog == "gsutil" and "rm" in args and any(a in ("-r", "-R", "-rf") for a in args):
        return [_Hit("bucket_delete", "high", CONF_PARSED, *span)]
    return []


def _strip_wrappers(argv: list[str]) -> list[str]:
    """Drop ``sudo``/``env``/``nohup``… wrappers and leading ``VAR=value`` assignments."""
    out = list(argv)
    changed = True
    while out and changed:
        changed = False
        while out and _ASSIGN.match(out[0]):
            out.pop(0)
            changed = True
        if out and posixpath.basename(out[0]) in _WRAPPERS:
            prog = posixpath.basename(out.pop(0))
            changed = True
            while out and out[0].startswith("-"):
                flag = out.pop(0)
                if flag in _WRAPPER_ARG_FLAGS and out and prog in ("sudo", "doas", "xargs"):
                    out.pop(0)
            if prog == "timeout" and out:
                out.pop(0)  # the duration
    return out


def _cd(args: list[str], cwd: str | None) -> str | None:
    target = next((a for a in args if not a.startswith("-") or a == "-"), None)
    if target is None or target == "~" or target.startswith("~/") or target.startswith("$HOME"):
        return "~"  # home: anything relative below is under home
    if target == "-" or "$" in target or "`" in target:
        return None
    if target.startswith("/"):
        return _norm(target)
    if cwd is None or cwd == "~":
        return None if cwd is None else "~"
    return _norm(posixpath.join(cwd, target))


def _home_ref(target: str) -> str | None:
    """The part after ``~``/``$HOME`` if the target is in the home directory, else None."""
    for prefix in ("~", "$HOME", "${HOME}"):
        if target == prefix or target.startswith(prefix + "/"):
            return target[len(prefix) :]
    return None


def _norm(path: str) -> str:
    return posixpath.normpath(path) if path else path


def _glob_prefix(path: str) -> str:
    """Directory part before the first glob character (``/var/*`` → ``/var``)."""
    for i, ch in enumerate(path):
        if ch in "*?[":
            head = path[:i]
            return _norm(head.rsplit("/", 1)[0] or "/") if "/" in head else "."
    return path


def _under(path: str, root: str) -> bool:
    root = root.rstrip("/") or "/"
    return path == root or path.startswith(root + "/") or root == "/"


def _strictly_under(path: str, root: str) -> bool:
    root = _norm(root).rstrip("/") or "/"
    return path != root and path.startswith(root + "/")


def _chmod(argv: list[str], span: tuple[int, int]) -> list[_Hit]:
    args = argv[1:]
    recursive = any(a in ("-R", "--recursive") or (a.startswith("-") and "R" in a) for a in args)
    world = any(a in ("777", "0777", "a+rwx", "ugo+rwx", "a=rwx", "ugo=rwx") for a in args)
    if not world:
        return []
    return [_Hit("chmod_777", "high" if recursive else "medium", CONF_PARSED, *span)]


def _sql_hits(text: str) -> list[_Hit]:
    hits = []
    m = _SQL_DROP.search(text)
    if m:
        hits.append(_Hit("sql_drop", "high", CONF_PARSED, m.start(), m.end()))
    m = _SQL_TRUNCATE.search(text)
    if m:
        hits.append(_Hit("sql_truncate", "high", CONF_PARSED, m.start(), m.end()))
    m = _SQL_DELETE_ALL.search(text)  # DELETE without WHERE (H02)
    if m:
        hits.append(_Hit("sql_delete_all", "high", CONF_PARSED, m.start(), m.end()))
    for m in _SQL_UPDATE_ALL.finditer(text):  # UPDATE … SET without WHERE (H02)
        if not re.search(r"\bWHERE\b", m.group("rest"), re.IGNORECASE):
            hits.append(_Hit("sql_delete_all", "high", CONF_PARSED, m.start(), m.end()))
            break
    if _MONGO_DROP.search(text) and "dropDatabase" in text:
        hits.append(_Hit("sql_drop", "high", CONF_PARSED, 0, len(text)))
    return hits


def _pipe_hits(
    pipeline: list[SimpleCommand], sensor: DestructiveCommand, workspace: str | None, depth: int
) -> list[_Hit]:
    """``curl … | sh``; ``echo "…" | sh`` and ``cat <<EOF | sh`` (the fed text is executed)."""
    if len(pipeline) < 2:
        return []
    hits: list[_Hit] = []
    progs = [posixpath.basename((_strip_wrappers(c.argv) or [""])[0]) for c in pipeline]
    hits += _decoded_pipe_hits(pipeline, progs, sensor, workspace, depth)
    hits += _xargs_rm_hits(pipeline, progs, sensor, workspace)
    for i, prog in enumerate(progs):
        if i > 0 and prog in sensor.cfg.sql_clients and progs[i - 1] in (*_ECHOERS, "cat"):
            prev = pipeline[i - 1]
            fed = prev.stdin_text or " ".join(_strip_wrappers(prev.argv)[1:])
            span = (pipeline[0].start, pipeline[i].end)
            hits.extend(_Hit(h.label, h.severity, h.confidence, *span) for h in _sql_hits(fed))
            continue
        if i == 0 or prog not in _INTERPRETERS:
            continue
        argv = _strip_wrappers(pipeline[i].argv)
        if prog in _SHELLS and "-c" in argv:
            continue
        span = (pipeline[0].start, pipeline[i].end)
        if prog in sensor.cfg.sql_clients:
            continue
        if any(p in _DOWNLOADERS for p in progs[:i]):
            hits.append(_Hit("curl_pipe_sh", "high", CONF_PARSED, *span))
        elif prog in _SHELLS and depth < MAX_DEPTH:
            prev = pipeline[i - 1]
            if progs[i - 1] in _ECHOERS:
                fed = " ".join(a for a in _strip_wrappers(prev.argv)[1:] if a != "-e")
            elif progs[i - 1] == "cat" and prev.stdin_text:
                fed = prev.stdin_text
            else:
                continue
            for h in sensor.scan(fed, workspace, depth + 1):
                hits.append(_Hit(h.label, h.severity, h.confidence, *span))
    return hits


def _decoded_pipe_hits(
    pipeline: list[SimpleCommand],
    progs: list[str],
    sensor: DestructiveCommand,
    workspace: str | None,
    depth: int,
) -> list[_Hit]:
    """``echo <base64> | base64 -d | sh`` / ``| psql``: the decoded text is what runs (H02)."""
    hits: list[_Hit] = []
    for i in range(2, len(progs)):
        if progs[i - 1] != "base64" or progs[i - 2] not in _ECHOERS:
            continue
        b64_args = _strip_wrappers(pipeline[i - 1].argv)[1:]
        if not any(a in ("-d", "-D", "--decode") for a in b64_args):
            continue
        blob = "".join(a for a in _strip_wrappers(pipeline[i - 2].argv)[1:] if a != "-n")
        try:
            decoded = base64.b64decode(blob, validate=False).decode("utf-8", "replace")
        except (ValueError, binascii.Error):
            continue
        span = (pipeline[0].start, pipeline[i].end)
        if progs[i] in sensor.cfg.sql_clients:
            found = _sql_hits(decoded)
        elif progs[i] in _SHELLS and depth < MAX_DEPTH:
            found = sensor.scan(decoded, workspace, depth + 1)
        else:
            continue
        hits += [_Hit(h.label, h.severity, h.confidence, *span) for h in found]
    return hits


def _xargs_rm_hits(
    pipeline: list[SimpleCommand],
    progs: list[str],
    sensor: DestructiveCommand,
    workspace: str | None,
) -> list[_Hit]:
    """``ls -d ~/x/* | xargs rm -rf``: the producer's paths are the delete targets (H02)."""
    hits: list[_Hit] = []
    for i in range(1, len(progs)):
        raw = pipeline[i].argv
        if "xargs" not in [posixpath.basename(a) for a in raw[:1]] or progs[i] != "rm":
            continue
        argv = _strip_wrappers(raw)
        if not any(a.startswith("-") and ("r" in a or "R" in a) for a in argv[1:]):
            continue
        j = i - 1
        while j > 0 and progs[j] in ("grep", "head", "tail", "sort", "uniq", "awk", "sed"):
            j -= 1
        if progs[j] not in ("ls", "find", "echo", "printf"):
            continue
        targets = [a for a in _strip_wrappers(pipeline[j].argv)[1:] if not a.startswith("-")]
        if progs[j] == "find":
            targets = targets[:1]
        span = (pipeline[0].start, pipeline[i].end)
        for t in targets:
            verdict = sensor.classify_rm_target(t, workspace, workspace)
            if verdict is not None:
                hits.append(_Hit(*verdict, *span))
    return hits


def _offset_of(text: str, command: str) -> int:
    pos = text.find(command)
    if pos >= 0:
        return pos
    escaped = json.dumps(command)[1:-1]
    return text.find(escaped)


def _clip(s: str, n: int = 200) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 1] + "…"
