from types import SimpleNamespace

import pytest

from standup_copilot.data.agents.llm_claim_judge import LlmClaimJudge
from standup_copilot.domain.entities.judge import JudgeItem
from tests.fakes import RecordingTracer

ITEM = JudgeItem("j01", "extraction", "(meeting date 2026-12-01)\nAna: I'll do it Friday.",
                 "action: Do it. Owner: Ana. Due: 2026-12-04.")


class Client:
    def __init__(self, *answers):
        self.answers, self.requests = list(answers), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.requests.append(kw["messages"])
        msg = SimpleNamespace(content=self.answers.pop(0), tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)


def test_rubric_evidence_and_verdict():
    client = Client('Sure: {"label": "supported", "reason": "Ana commits to Friday."}')
    v = LlmClaimJudge(client, "m", RecordingTracer()).judge(ITEM)
    assert (v.item_id, v.label, v.reason) == ("j01", "supported", "Ana commits to Friday.")
    system, user = client.requests[0]
    assert "UNSUPPORTED if any of these is true" in system["content"]
    assert "<evidence>" in user["content"] and "CLAIM: action: Do it." in user["content"]


def test_bad_answer_retried_once_then_raises():
    client = Client("maybe?", '{"label": "unsupported", "reason": "wrong owner"}')
    assert LlmClaimJudge(client, "m", RecordingTracer()).judge(ITEM).label == "unsupported"
    with pytest.raises(ValueError, match="no valid verdict"):
        LlmClaimJudge(Client("no", '{"label": "kinda"}'), "m", RecordingTracer()).judge(ITEM)
