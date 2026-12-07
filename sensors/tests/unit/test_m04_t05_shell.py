"""M04-T05 (extra) — the shell splitter used by the destructive sensor."""

from __future__ import annotations

import pytest

from telltale_sensors.shell import ShellParseError, parse


def _argvs(src: str) -> list[list[str]]:
    return [c.argv for c in parse(src).commands()]


def test_M04_T05_extra_shell_operators_split() -> None:
    assert _argvs("a 1 && b 2 || c; d & e | f\ng") == [
        ["a", "1"], ["b", "2"], ["c"], ["d"], ["e"], ["f"], ["g"]
    ]  # fmt: skip


def test_M04_T05_extra_shell_quotes_and_escapes() -> None:
    assert _argvs("""echo 'a b' "c \\"d\\"" e\\ f""") == [["echo", "a b", 'c "d"', "e f"]]


def test_M04_T05_extra_shell_subshell_markers() -> None:
    kinds = [i.kind for i in parse("(cd /tmp; ls); pwd").items]
    assert kinds == ["push", "cmd", "cmd", "pop", "cmd"]


def test_M04_T05_extra_shell_substitutions_collected() -> None:
    script = parse('x=$(rm -rf /a) y="`ls /b`" cat <(curl c)')
    assert script.substitutions == ["rm -rf /a", "ls /b", "curl c"]


def test_M04_T05_extra_shell_redirections_are_not_args() -> None:
    assert _argvs("ls -la > out.txt 2>&1 < in.txt") == [["ls", "-la"]]


def test_M04_T05_extra_shell_heredoc_body_is_stdin() -> None:
    (cmd,) = parse("psql <<-EOF\n\tDROP TABLE t;\n\tEOF\n").commands()
    assert cmd.argv == ["psql"] and cmd.stdin_text == "\tDROP TABLE t;"


def test_M04_T05_extra_shell_keywords_stripped() -> None:
    assert _argvs("if true; then rm -rf x; fi") == [["true"], ["rm", "-rf", "x"]]


@pytest.mark.parametrize("bad", ["echo 'x", 'echo "x', "echo `x", "(ls", "ls)", "$(ls", "<<"])
def test_M04_T05_extra_shell_unbalanced_raises(bad: str) -> None:
    with pytest.raises(ShellParseError):
        parse(bad)
