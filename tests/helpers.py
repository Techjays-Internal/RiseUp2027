import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bosops.runbooks import SimEnv, load_specs  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = datetime(2026, 12, 17, 10, 0, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


def guardrails():
    return json.loads((ROOT / "policy" / "guardrails.json").read_text())


def make(env_name="bos-dev", deploys=None):
    from bosops.gate import OperatorConsole, ProposalClient
    clock = FakeClock()
    tmp = tempfile.mkdtemp()
    specs, g = load_specs(), guardrails()
    env = SimEnv(env_name, deploys=deploys or [
        {"ts": "2026-12-17T09:00:00Z", "service": "salesops", "from_version": "v2.3.4", "to_version": "v2.4.0",
         "summary": "x", "author": "a", "status": "success"}], clock=clock)
    return (ProposalClient(tmp, specs, g, clock), OperatorConsole(tmp, specs, g, clock), env, clock, tmp)


def by_label(label):
    """Incident ids are opaque (the agent must not see scenario names); tests look them up by label."""
    for f in (ROOT / "answers").glob("*.json"):
        a = json.loads(f.read_text())
        if a.get("label") == label:
            return ROOT / "incidents" / a["id"]
    raise KeyError(label)
