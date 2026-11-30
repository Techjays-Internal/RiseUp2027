"""Week 1: the agent. One mail in, one structured triage record out.

Week 2 wraps this in a harness (tools, memory, feedback, guardrails); this file stays the
single place that talks to the model, so a model swap is a constructor argument.
"""

import re
import time
from dataclasses import dataclass, field
from importlib import resources

import anthropic

from triage.schema import Mail, TriageResult

DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_EFFORT = "medium"
MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"

# US$ per million tokens (input, output), first-party API, Dec 2026.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}


@dataclass
class TriageRun:
    """One call: the record (or why there is none) plus what it cost."""

    mail_id: str
    model: str
    served_by: str
    result: TriageResult | None
    error: str | None
    input_tokens: int
    output_tokens: int
    latency_s: float
    cost_usd: float | None
    flags: list[str] = field(default_factory=list)  # set by the graph's check step
    backend: str = "api"  # "api" (Anthropic SDK) or "subapi" (Claude Code CLI gateway)


def load_prompt(version: str) -> str:
    return resources.files("triage.prompts").joinpath(f"triage_{version}.md").read_text(
        encoding="utf-8"
    )


_FENCE_TAG = re.compile(r"<(/?)mail\s*>", re.IGNORECASE)


def _defuse(text: str) -> str:
    """Sender text must not be able to close the fence and talk outside it."""
    return _FENCE_TAG.sub(r"[\1mail]", text)


def render_mail(mail: Mail) -> str:
    """The received time is ours and sits outside the fence; everything the sender
    wrote (From, Subject, body) sits inside it."""
    received = mail.received_at.strftime("%A %d %B %Y, %H:%M").replace(" 0", " ")
    sender, subject, body = (_defuse(t) for t in (mail.sender, mail.subject, mail.body))
    return (
        f"Received by Harborline: {received}\n\n"
        f"<mail>\nFrom: {sender}\nSubject: {subject}\n\n{body}\n</mail>"
    )


def cost_of(model: str, input_tokens: int, output_tokens: int) -> float | None:
    price = PRICES.get(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


class TriageAgent:
    backend = "api"

    def __init__(
        self,
        client: anthropic.Anthropic,
        model: str = DEFAULT_MODEL,
        effort: str = DEFAULT_EFFORT,
        prompt_version: str = "v1",
    ) -> None:
        self.client = client
        self.model = model
        self.effort = effort
        self.prompt_version = prompt_version
        self.system = load_prompt(prompt_version)

    def triage(self, mail: Mail) -> TriageRun:
        started = time.perf_counter()
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=MAX_TOKENS,
            system=self.system,
            messages=[{"role": "user", "content": render_mail(mail)}],
            output_format=TriageResult,
            output_config={"effort": self.effort},
            # On a policy decline the API re-runs on the model's default fallback.
            # served_by records which model actually answered, so the eval can tell.
            betas=[FALLBACK_BETA],
            fallbacks="default",
        )
        latency = time.perf_counter() - started

        result, error = None, None
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            error = f"refusal ({category})"
        elif response.stop_reason == "max_tokens":
            error = "max_tokens"
        else:
            result = response.parsed_output

        usage = response.usage
        return TriageRun(
            mail_id=mail.id,
            model=self.model,
            served_by=response.model,
            result=result,
            error=error,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            latency_s=latency,
            cost_usd=cost_of(response.model, usage.input_tokens, usage.output_tokens),
        )
