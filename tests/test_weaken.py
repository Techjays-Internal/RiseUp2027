"""The evals must score a weakened agent lower than the real one."""

import re

import pytest

from agent import tools
from evals import run_evals

ONLY = "c01-ne-monsoon-lead1,c02-march-lead3,c08-april-lead1,r01-other-city"


def _passed(capsys, argv: list[str]) -> int:
    run_evals.main(["--only", ONLY, *argv])
    return int(re.search(r"(\d+)/\d+ cases passed", capsys.readouterr().out).group(1))


@pytest.mark.parametrize("tool", ["find_similar_days", "get_past_errors"])
def test_removing_a_tool_lowers_the_score(capsys, monkeypatch, tool):
    # A copy, so the tool is back for every other test.
    monkeypatch.setattr(tools, "TOOLS", dict(tools.TOOLS))
    full = _passed(capsys, [])
    weak = _passed(capsys, ["--weaken", tool])
    assert full == 4
    assert weak < full


def test_unknown_tool_is_refused():
    with pytest.raises(SystemExit):
        run_evals.main(["--only", ONLY, "--weaken", "no_such_tool"])
