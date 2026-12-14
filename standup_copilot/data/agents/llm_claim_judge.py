"""LLM-as-judge for "is this claim supported by its evidence?" (rubric in domain)."""
import json
from typing import Any

from standup_copilot.data.agents.loop_support import call_model
from standup_copilot.domain.entities.judge import RUBRIC, JudgeItem, JudgeVerdict
from standup_copilot.domain.repositories.claim_judge import ClaimJudge
from standup_copilot.domain.repositories.tracer import Tracer

ANSWER = ('Answer with JSON only: {"label": "supported" | "unsupported", '
          '"reason": "<one short sentence>"}')


def _parse(text: str) -> dict:
    start, end = text.find("{"), text.rfind("}")
    data = json.loads(text[start:end + 1]) if 0 <= start < end else None
    if not isinstance(data, dict) or data.get("label") not in ("supported", "unsupported"):
        raise ValueError(f"not a verdict: {text[:120]!r}")
    return data


class LlmClaimJudge(ClaimJudge):
    def __init__(self, client: Any, model: str, tracer: Tracer) -> None:
        self._client, self._model, self._tracer = client, model, tracer

    def judge(self, item: JudgeItem) -> JudgeVerdict:
        messages = [{"role": "system", "content": f"{RUBRIC}\n\n{ANSWER}"},
                    {"role": "user", "content":
                     f"<evidence>\n{item.evidence}\n</evidence>\n\nCLAIM: {item.claim}"}]
        last: Exception | None = None
        for _ in range(2):
            reply = call_model(self._client, self._model, messages, None, self._tracer)
            try:
                data = _parse(reply.content or "")
            except (ValueError, json.JSONDecodeError) as e:
                last = e
                self._tracer.log("submit", "judge", item.id, None, error=f"rejected: {e}")
                messages += [{"role": "assistant", "content": reply.content or ""},
                             {"role": "user", "content": f"That was not valid. {ANSWER}"}]
                continue
            self._tracer.log("submit", "judge", item.id, "ok")
            return JudgeVerdict(item.id, data["label"], str(data.get("reason", ""))[:300])
        raise ValueError(f"judge gave no valid verdict for {item.id}: {last}")
