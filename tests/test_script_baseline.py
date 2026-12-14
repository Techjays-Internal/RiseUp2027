from tests.test_env import CASE
from verity.sources.env import FixtureEnv
from verity.agent.loop import run_assessment
from verity.agent.script_baseline import ScriptModel


def test_script_finds_missing_dmarc(tmp_path):
    case = {**CASE, "checks": {**CASE["checks"], "email": {"spf": "v=spf1 -all", "dmarc": None}}}
    r = run_assessment(FixtureEnv(case), ScriptModel(), trace_dir=tmp_path)
    assert r.stop_reason == "finished" and "no_dmarc" in [f.weakness for f in r.findings]
