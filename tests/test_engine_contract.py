"""Both engines must pass the same golden cases. This is the guard against being forced to switch:
if the framework engine ever has to be replaced, the hand-written loop (and any new adapter) is held
to the same contract."""
import json
import pathlib
import tempfile
from datetime import datetime

import pytest

from agent.engine import investigate
from agent.policy import Policy
from agent.schemas import Period
from agent.store import LogStore
from agent.trace import Trace
from evals.fake_model import ScriptedModel, pai_function_model
from evals.graders.code import grade

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"
# Cases built to defeat a signature-only policy (the scripted stand-in): a base64-wrapped payload only a decoding step
# reveals, and a campaign spread over six IPs with four hits each. The stand-in is expected to miss them; the engine must
# still finish cleanly with a submitted report. A real model is what these cases measure.
BEYOND_THE_SCRIPTED_POLICY = {"36_base64_sqli", "41_distributed_low_slow_sqli"}


@pytest.mark.parametrize("case", sorted(p.name for p in CASES.iterdir() if p.is_dir()))
@pytest.mark.parametrize("engine", ["pydantic_ai", "raw"])
def test_engine_passes_golden_case(case, engine):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    period = Period(start=datetime.fromisoformat(key["period"]["start"]), end=datetime.fromisoformat(key["period"]["end"]))
    kw = {"model": pai_function_model()} if engine == "pydantic_ai" else {"model": "fake", "complete": ScriptedModel()}
    report, run, _ = investigate(period, store, engine=engine, trace=Trace(directory=pathlib.Path(tempfile.mkdtemp())),
                              policy=Policy(key.get("policy", {}).get("allowlist", [])), **kw)
    g = grade(key, report.model_dump(mode="json"), store)
    if case not in BEYOND_THE_SCRIPTED_POLICY:
        assert g["passed"], (engine, case, g["failed"])
    assert run.stop_reason == "submitted" and not report.incomplete


def test_cli_fake_model_runs_without_a_key(tmp_path):
    """`sherlog investigate --model fake` shows the whole flow offline, on both engines, with exit code 0."""
    import os, pathlib, subprocess, sys
    root = pathlib.Path(__file__).resolve().parents[1]
    case = root / "evals/cases/dev/03_sqli_single_a/window.parquet"
    for engine in ("pydantic_ai", "raw"):
        env = {**os.environ, "ANTHROPIC_API_KEY": "", "PYDANTIC_AI_NO_BANNER": "1"}
        r = subprocess.run([sys.executable, "-m", "agent.cli", "investigate", "--logs", str(case), "--from",
                            "2020-07-18T10:00:00Z", "--to", "2020-07-18T11:00:00Z", "--model", "fake", "--engine", engine,
                            "--out", str(tmp_path)], capture_output=True, text=True, cwd=root, env=env)
        assert r.returncode == 0 and "verdict: attack" in r.stdout, (engine, r.stdout, r.stderr)


def test_cli_exits_nonzero_when_the_key_is_missing(tmp_path):
    import os, pathlib, subprocess, sys
    root = pathlib.Path(__file__).resolve().parents[1]
    case = root / "evals/cases/dev/03_sqli_single_a/window.parquet"
    env = {**os.environ, "ANTHROPIC_API_KEY": "", "PYDANTIC_AI_NO_BANNER": "1"}  # empty: .env cannot override it
    r = subprocess.run([sys.executable, "-m", "agent.cli", "investigate", "--logs", str(case), "--from",
                        "2020-07-18T10:00:00Z", "--to", "2020-07-18T11:00:00Z", "--model", "anthropic/claude-haiku-5-5",
                        "--out", str(tmp_path)], capture_output=True, text=True, cwd=root, env=env)
    assert r.returncode == 1 and "ANTHROPIC_API_KEY" in r.stderr
