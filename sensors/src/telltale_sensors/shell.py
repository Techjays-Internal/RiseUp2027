"""A small POSIX-shell splitter for the destructive-command sensor (DECISIONS.md M04-Q2).

Not a full shell parser: enough to find the *executed* simple commands in agent tool calls.
Handles single/double quotes, backslash escapes, ``&&``, ``||``, ``;``, ``&``, newlines, pipes,
``( ... )`` subshells, ``$( ... )`` / backtick command substitution and ``<( ... )`` process
substitution (parsed recursively), redirections and here-documents (body kept as stdin text).
Raises ``ShellParseError`` on unbalanced quotes or parentheses; callers fall back to regex.

Written in-house instead of using ``bashlex`` (GPLv3+, checked on PyPI 2026-12-05).
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_DEPTH = 5
_OPERATORS = ("&&", "||", ";;", "|&", ";", "|", "&", "\n")
_REDIRECTS = ("&>>", "&>", ">>", ">&", "<&", "<>", ">|", ">", "<")
_KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time"}
_END_KEYWORDS = {"fi", "done", "esac", "}"}


class ShellParseError(ValueError):
    pass


@dataclass
class Word:
    text: str  # value with quotes removed and escapes applied
    start: int  # offsets in the parsed string
    end: int
    quoted: bool = False  # any part was quoted
    expansion: bool = False  # contains an unquoted/double-quoted $VAR, $(...) or `...`


@dataclass
class SimpleCommand:
    words: list[Word]
    start: int
    end: int
    pipe_index: int = 0  # position in its pipeline (0 = first)
    pipeline_id: int = 0
    stdin_text: str | None = None  # here-document body
    substitutions: list[str] = field(default_factory=list)

    @property
    def argv(self) -> list[str]:
        return [w.text for w in self.words]


@dataclass
class Item:
    """One step of a parsed script: a command, or entering/leaving a subshell."""

    kind: str  # "cmd" | "push" | "pop"
    command: SimpleCommand | None = None


@dataclass
class Script:
    source: str
    items: list[Item]
    substitutions: list[str]  # bodies of $(...), `...`, <(...), parsed separately

    def commands(self) -> list[SimpleCommand]:
        return [i.command for i in self.items if i.kind == "cmd" and i.command is not None]


def parse(source: str) -> Script:
    """Parse a command string. Any malformed input raises ``ShellParseError``."""
    try:
        return _Parser(source).parse()
    except ShellParseError:
        raise
    except (IndexError, AssertionError, RecursionError, ValueError) as exc:
        raise ShellParseError(f"cannot parse: {type(exc).__name__}") from None


class _Parser:
    def __init__(self, source: str) -> None:
        self.s = source
        self.i = 0
        self.items: list[Item] = []
        self.subs: list[str] = []
        self.words: list[Word] = []
        self.cmd_subs: list[str] = []
        self.cmd_start: int | None = None
        self.pipeline_id = 0
        self.pipe_index = 0
        self.redirect_next = False
        self.heredocs: list[tuple[str, bool, SimpleCommand | None]] = []
        self.pending_heredoc: tuple[str, bool] | None = None
        self.depth = 0

    # --- driver -----------------------------------------------------------------------

    def parse(self) -> Script:
        s = self.s
        while self.i < len(s):
            c = s[self.i]
            if c in " \t\r":
                self.i += 1
                continue
            if c == "#" and self._at_word_start():
                while self.i < len(s) and s[self.i] != "\n":
                    self.i += 1
                continue
            if c == "\\" and self.i + 1 < len(s) and s[self.i + 1] == "\n":
                self.i += 2
                continue
            op = self._operator()
            if op is not None:
                self._end_command(op)
                continue
            if c == "(" and not self.words:
                self._end_command(None)
                self.items.append(Item("push"))
                self.depth += 1
                self.i += 1
                continue
            if c == ")":
                if self.depth == 0:
                    raise ShellParseError(f"unbalanced ')' at {self.i}")
                self._end_command(None)
                self.items.append(Item("pop"))
                self.depth -= 1
                self.i += 1
                continue
            if c in "<>" and s.startswith(("<(", ">("), self.i):
                body, end = _balanced(s, self.i + 1)
                self.cmd_subs.append(body)
                self.i = end
                continue
            if s.startswith("<<", self.i) and not s.startswith("<<<", self.i):
                self.i += 2
                strip = False
                if self.i < len(s) and s[self.i] == "-":
                    strip = True
                    self.i += 1
                while self.i < len(s) and s[self.i] in " \t":
                    self.i += 1
                delim = self._word()
                self.pending_heredoc = (delim.text, strip)
                continue
            red = self._redirect()
            if red:
                self.redirect_next = True
                continue
            word = self._word()
            if self.redirect_next:
                self.redirect_next = False
                continue
            if self.cmd_start is None:
                self.cmd_start = word.start
            self.words.append(word)
        if self.depth != 0:
            raise ShellParseError("unbalanced '('")
        self._end_command(None)
        return Script(self.s, self.items, self.subs)

    def _at_word_start(self) -> bool:
        return self.i == 0 or self.s[self.i - 1] in " \t\n;&|()"

    def _operator(self) -> str | None:
        for op in _OPERATORS:
            if self.s.startswith(op, self.i):
                if op == "&" and self.s.startswith(("&>", "&>>"), self.i):
                    return None
                self.i += len(op)
                return op
        return None

    def _redirect(self) -> bool:
        s = self.s
        j = self.i
        while j < len(s) and s[j].isdigit():
            j += 1
        for r in _REDIRECTS:
            if s.startswith(r, j):
                self.i = j + len(r)
                # `2>&1`-style: the target is part of the operator
                if (
                    r in (">&", "<&")
                    and self.i < len(s)
                    and (s[self.i].isdigit() or s[self.i] == "-")
                ):
                    self.i += 1
                    return True
                while self.i < len(s) and s[self.i] in " \t":
                    self.i += 1
                return True
        return False

    def _end_command(self, op: str | None) -> None:
        if self.words:
            words = list(self.words)
            while words and words[0].text in _KEYWORDS and not words[0].quoted:
                words.pop(0)
            if words and not (len(words) == 1 and words[0].text in _END_KEYWORDS):
                cmd = SimpleCommand(
                    words=words,
                    start=self.cmd_start if self.cmd_start is not None else 0,
                    end=self.words[-1].end,
                    pipe_index=self.pipe_index,
                    pipeline_id=self.pipeline_id,
                    substitutions=list(self.cmd_subs),
                )
                self.items.append(Item("cmd", cmd))
                if self.pending_heredoc is not None:
                    self.heredocs.append((*self.pending_heredoc, cmd))
                    self.pending_heredoc = None
        elif self.pending_heredoc is not None:
            self.heredocs.append((*self.pending_heredoc, None))
            self.pending_heredoc = None
        self.subs.extend(self.cmd_subs)
        self.words, self.cmd_subs, self.cmd_start = [], [], None
        self.redirect_next = False
        if op in ("|", "|&"):
            self.pipe_index += 1
        elif op is not None or self.items:
            self.pipeline_id += 1
            self.pipe_index = 0
        if op == "\n" and self.heredocs:
            self._read_heredocs()

    def _read_heredocs(self) -> None:
        s = self.s
        for delim, strip, cmd in self.heredocs:
            body: list[str] = []
            while self.i < len(s):
                nl = s.find("\n", self.i)
                line = s[self.i : nl if nl >= 0 else len(s)]
                self.i = nl + 1 if nl >= 0 else len(s)
                if (line.lstrip("\t") if strip else line) == delim:
                    break
                body.append(line)
            if cmd is not None:
                cmd.stdin_text = "\n".join(body)
        self.heredocs = []

    # --- words ------------------------------------------------------------------------

    def _word(self) -> Word:
        s = self.s
        start = self.i
        out: list[str] = []
        quoted = expansion = False
        if self.i >= len(s):
            raise ShellParseError("expected a word at end of input")
        while self.i < len(s):
            c = s[self.i]
            if c in " \t\r\n;&|()<>":
                break
            if c == "'":
                end = s.find("'", self.i + 1)
                if end < 0:
                    raise ShellParseError(f"unterminated single quote at {self.i}")
                out.append(s[self.i + 1 : end])
                quoted = True
                self.i = end + 1
            elif c == '"':
                quoted = True
                expansion |= self._double_quoted(out)
            elif c == "\\":
                if self.i + 1 < len(s):
                    out.append(s[self.i + 1])
                self.i += 2
            elif c == "`":
                end = self.i + 1
                while end < len(s) and s[end] != "`":
                    end += 2 if s[end] == "\\" else 1
                if end >= len(s):
                    raise ShellParseError(f"unterminated backtick at {self.i}")
                self.cmd_subs.append(s[self.i + 1 : end])
                out.append(s[self.i : end + 1])
                expansion = True
                self.i = end + 1
            elif c == "$" and s.startswith("$(", self.i):
                body, end = _balanced(s, self.i + 1)
                if not s.startswith("$((", self.i):
                    self.cmd_subs.append(body)
                out.append(s[self.i : end])
                expansion = True
                self.i = end
            elif c == "$":
                expansion = True
                out.append(c)
                self.i += 1
            else:
                out.append(c)
                self.i += 1
        if self.i == start:
            raise ShellParseError(f"unexpected character {s[start]!r} at {start}")
        return Word("".join(out), start, self.i, quoted, expansion)

    def _double_quoted(self, out: list[str]) -> bool:
        s = self.s
        self.i += 1
        expansion = False
        while self.i < len(s):
            c = s[self.i]
            if c == '"':
                self.i += 1
                return expansion
            if c == "\\" and self.i + 1 < len(s) and s[self.i + 1] in '"\\$`\n':
                out.append(s[self.i + 1])
                self.i += 2
            elif c == "$" and s.startswith("$(", self.i):
                body, end = _balanced(s, self.i + 1)
                if not s.startswith("$((", self.i):
                    self.cmd_subs.append(body)
                out.append(s[self.i : end])
                expansion = True
                self.i = end
            elif c == "`":
                end = s.find("`", self.i + 1)
                if end < 0:
                    raise ShellParseError("unterminated backtick")
                self.cmd_subs.append(s[self.i + 1 : end])
                out.append(s[self.i : end + 1])
                expansion = True
                self.i = end + 1
            else:
                if c == "$":
                    expansion = True
                out.append(c)
                self.i += 1
        raise ShellParseError("unterminated double quote")


def _balanced(s: str, open_idx: int) -> tuple[str, int]:
    """Body of the parenthesised group starting at ``s[open_idx] == '('`` and the index after
    its closing ``)``; quotes inside are respected."""
    assert s[open_idx] == "("
    depth = 0
    i = open_idx
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "'":
            end = s.find("'", i + 1)
            if end < 0:
                raise ShellParseError("unterminated single quote")
            i = end + 1
            continue
        if c == '"':
            i += 1
            while i < len(s) and s[i] != '"':
                i += 2 if s[i] == "\\" else 1
            if i >= len(s):
                raise ShellParseError("unterminated double quote")
            i += 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return s[open_idx + 1 : i], i + 1
        i += 1
    raise ShellParseError("unbalanced '(' in substitution")
