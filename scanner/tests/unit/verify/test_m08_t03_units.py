"""M08-T03 extras: AST check rules, runtime timeout, coverage vs proxy, smoke span checks."""

from __future__ import annotations

import sys
from pathlib import Path

from telltale_core.backends import ComputeRuntime, SandboxSpec
from telltale_scanner.verify import ast_check
from telltale_scanner.verify.coverage import coverage_vs_proxy
from telltale_scanner.verify.runtime import LocalRuntime, base_env
from telltale_scanner.verify.smoke import check_spans, env_names
from telltale_scanner.verify.tests_runner import run_tests

BASE = "import os\n\n\ndef f(x):\n    y = x + 1\n    return y\n"


def test_M08_T03_extra_ast_allows_only_telltale_edits() -> None:
    ok = 'import os\nimport telltale\n\n\n@telltale.capture(endpoint="ep_1", kind="tool")\n' + (
        "def f(x):\n    y = x + 1\n    return y\n"
    )
    assert ast_check.check_python("a.py", BASE, ok) == []
    hidden = ok.replace('kind="tool"', "kind=os.system('rm -rf /')")
    assert any("must be a constant" in p for p in ast_check.check_python("a.py", BASE, hidden))
    removed = "import os\n\n\ndef f(x):\n    return x + 1\n"
    probs = ast_check.check_python("a.py", BASE, removed)
    assert probs and "non-Telltale change" in probs[0]
    assert ast_check.check_python("new.py", None, "x = 1\n") == [
        "new.py: new Python file (patches may not add modules)"
    ]


def test_M08_T03_extra_ast_config_rules() -> None:
    assert ast_check.check_config(".env.example", "A=1\n", "A=1\nTELLTALE_ENABLED=true\n") == []
    assert ast_check.check_config(".env.example", "A=1\n", "A=2\n")
    assert ast_check.check_config(".env.example", "", "EVIL=1\n")
    assert ast_check.check_config("requirements.txt", "x\n", "x\ntelltale-sdk>=0.1\n") == []
    assert ast_check.check_config("requirements.txt", "x\n", "x\nrequests\n")
    a = '[project]\nname="a"\ndependencies=["x"]\n'
    b = '[project]\nname="a"\ndependencies=["x", "telltale-sdk>=0.1"]\n'
    assert ast_check.check_config("pyproject.toml", a, b) == []
    assert ast_check.check_config("pyproject.toml", a, b.replace('"x"', '"y"'))
    assert ast_check.check_config("setup.py", "", "x") == ["setup.py: not in the allowed edit set"]


def test_M08_T03_extra_local_runtime_is_a_compute_runtime_with_timeout(tmp_path: Path) -> None:
    rt = LocalRuntime()
    assert isinstance(rt, ComputeRuntime)
    res = rt.run(
        SandboxSpec(
            name="sleep",
            image="local",
            command=[sys.executable, "-c", "import time; print('hi', flush=True); time.sleep(30)"],
            workdir=str(tmp_path),
            timeout_s=1,
        )
    )
    assert res.timed_out and res.exit_code is None and "hi" in res.logs_tail
    env = base_env({"X": "1"})
    assert env["X"] == "1" and not any(k.endswith("API_KEY") for k in env)


def test_M08_T03_extra_target_tests_timeout_counts_as_failure(tmp_path: Path) -> None:
    (tmp_path / "test_slow.py").write_text(
        "import time\n\ndef test_slow():\n    time.sleep(30)\n", encoding="utf-8"
    )
    run = run_tests(LocalRuntime(), tmp_path, timeout_s=2)
    assert run.ran and run.timed_out and "<timeout>" in run.failed
    empty = tmp_path / "empty"
    empty.mkdir()
    assert run_tests(LocalRuntime(), empty, timeout_s=5).ran is False


def _row(span: str, parent: str | None, ep: str | None = None, **kw) -> dict:  # noqa: ANN003
    return {
        "span_id": span,
        "trace_id": kw.get("trace", "t1"),
        "parent_span_id": parent,
        "session_id": kw.get("session", "s1"),
        "endpoint_id": ep,
        "name": span,
        "layer": kw.get("layer", "L3"),
        "model": kw.get("model"),
    }


def test_M08_T03_extra_smoke_span_checks() -> None:
    rows = [_row("a", "root", "ep_1"), _row("b", "a", "ep_2")]
    assert check_spans(rows, session_id="s1", trace_id="t1", parent_id="root", expected=["ep_1"])[
        :3
    ] == (True, True, ["ep_1"])
    bad = [_row("a", "zzz", "ep_1", session="other")]
    s_ok, p_ok, matched, problems = check_spans(
        bad, session_id="s1", trace_id="t1", parent_id="root", expected=["ep_1", "ep_9"]
    )
    assert not s_ok and not p_ok and matched == ["ep_1"]
    assert any("ep_9" in p for p in problems)
    assert check_spans([], session_id="s", trace_id="t", parent_id="p", expected=[])[3] == [
        "smoke run exported no spans"
    ]


def test_M08_T03_extra_coverage_vs_proxy() -> None:
    assert coverage_vs_proxy([_row("a", None)]) is None
    rows = [
        _row("p1", None, layer="L0", model="gpt"),
        _row("p2", None, layer="L0", model="claude", trace="t2"),
        _row("s1", None, layer="L1", model="gpt"),
    ]
    assert coverage_vs_proxy(rows) == {"proxy_calls": 2, "matched": 1, "ratio": 0.5}


def test_M08_T03_extra_env_names_found_in_code(tmp_path: Path) -> None:
    (tmp_path / "a.py").write_text(
        'import os\nU = os.environ["INFERENCE_URL"]\nT = os.getenv("TOKEN")\n', encoding="utf-8"
    )
    assert env_names(tmp_path, ["a.py"]) == {"INFERENCE_URL": True, "TOKEN": False}
