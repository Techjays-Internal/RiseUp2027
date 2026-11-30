"""Optional backend: Claude through SubAPI, a local OpenAI-compatible gateway over the Claude
Code CLI (https://github.com/arjun-techjays/subAPI), so the agent can run on a Claude
subscription instead of an API key.

Development only. The CLI wraps our prompt in its own, so token counts include its overhead,
latency includes starting the CLI, and there is no refusal fallback. Treat the scores as real
and the cost and latency as rough; final numbers come from the API backend (agent.py).
"""

import time

import anthropic
import openai
from pydantic import ValidationError

from triage.agent import DEFAULT_EFFORT, DEFAULT_MODEL, TriageRun, cost_of, load_prompt, render_mail
from triage.schema import Mail, TriageResult

DEFAULT_BASE_URL = "http://127.0.0.1:8787/v1"
# The same schema the API backend sends, in the shape Claude's structured outputs accept.
SCHEMA = anthropic.transform_schema(TriageResult)
# Recorded against the mail and the run moves on. Anything else (bad request, gateway not
# running) stops the run. 429 here usually means the subscription window is used up.
TRANSIENT = (openai.RateLimitError, openai.InternalServerError, openai.APITimeoutError)


def make_client(base_url: str = DEFAULT_BASE_URL, api_key: str = "local-dev") -> openai.OpenAI:
    # No retries: a retry loop only burns allowance (SubAPI README). Timeout covers its queue.
    return openai.OpenAI(base_url=base_url, api_key=api_key, max_retries=0, timeout=480)


class SubApiAgent:
    """Same shape as TriageAgent: .triage(mail) -> TriageRun, plus model/effort/prompt_version."""

    backend = "subapi"

    def __init__(
        self,
        client: openai.OpenAI,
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
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                reasoning_effort=self.effort,
                messages=[
                    {"role": "system", "content": self.system},
                    {"role": "user", "content": render_mail(mail)},
                ],
                response_format={
                    "type": "json_schema",
                    "json_schema": {"name": "triage_record", "schema": SCHEMA},
                },
            )
        except TRANSIENT as exc:
            return self._failed(mail, started, _describe(exc))
        latency = time.perf_counter() - started

        choice = response.choices[0]
        result, error = None, None
        if choice.finish_reason == "length":
            error = "max_tokens"
        else:
            try:
                result = TriageResult.model_validate_json(choice.message.content or "")
            except ValidationError as exc:
                error = f"invalid record ({exc.error_count()} errors)"

        usage = response.usage
        input_tokens = usage.prompt_tokens if usage else 0
        output_tokens = usage.completion_tokens if usage else 0
        return TriageRun(
            mail_id=mail.id,
            model=self.model,
            served_by=self.model,
            result=result,
            error=error,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_s=latency,
            cost_usd=cost_of(self.model, input_tokens, output_tokens) if usage else None,
            backend=self.backend,
        )

    def _failed(self, mail: Mail, started: float, error: str) -> TriageRun:
        return TriageRun(
            mail_id=mail.id, model=self.model, served_by=self.model, result=None, error=error,
            input_tokens=0, output_tokens=0, latency_s=time.perf_counter() - started,
            cost_usd=0.0, backend=self.backend,
        )


def _describe(exc: Exception) -> str:
    if isinstance(exc, openai.APIStatusError):
        body = exc.body if isinstance(exc.body, dict) else {}
        err = body.get("error", body) if isinstance(body, dict) else {}
        code = err.get("code") if isinstance(err, dict) else None
        return f"subapi {exc.status_code} {code or ''}: {err.get('message', exc.message)}".strip()
    return f"subapi {type(exc).__name__}"
