"""The SubAPI backend, offline: a fake OpenAI-style client stands in for the gateway."""

import json
from types import SimpleNamespace

import httpx
import openai

from test_agent import MAIL, RECORD
from triage.cli import DEFAULT_GOLD, main
from triage.evaluate import format_markdown, format_report, load_gold, run_eval
from triage.graph import TriagePipeline
from triage.schema import LineItem, TriageResult
from triage.subapi import SCHEMA, SubApiAgent


class FakeCompletions:
    def __init__(self, respond):
        self.respond = respond
        self.requests = []

    def create(self, **request):
        self.requests.append(request)
        return self.respond(request)


def fake_client(respond):
    return SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(respond)))


def reply(content, finish_reason="stop", usage=(1500, 300)):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content),
                                 finish_reason=finish_reason)],
        usage=SimpleNamespace(prompt_tokens=usage[0], completion_tokens=usage[1]) if usage else None,
    )


def status_error(cls, status, code, message):
    request = httpx.Request("POST", "http://127.0.0.1:8787/v1/chat/completions")
    body = {"error": {"code": code, "message": message}}
    response = httpx.Response(status, request=request, json=body)
    return cls(message, response=response, body=body)


def test_request_uses_only_what_the_gateway_accepts():
    client = fake_client(lambda r: reply(RECORD.model_dump_json()))
    SubApiAgent(client, effort="medium").triage(MAIL)
    request = client.chat.completions.requests[0]
    assert set(request) == {"model", "reasoning_effort", "messages", "response_format"}
    assert request["model"] == "claude-opus-5-5" and request["reasoning_effort"] == "medium"
    assert [m["role"] for m in request["messages"]] == ["system", "user"]
    assert "Harborline" in request["messages"][0]["content"]
    assert "<mail>" in request["messages"][1]["content"]
    fmt = request["response_format"]
    assert fmt["type"] == "json_schema" and fmt["json_schema"]["schema"] == SCHEMA
    assert SCHEMA["type"] == "object"


def test_reply_is_parsed_into_a_validated_record_with_usage_and_cost():
    run = SubApiAgent(fake_client(lambda r: reply(RECORD.model_dump_json()))).triage(MAIL)
    assert run.result == RECORD and run.error is None
    assert run.backend == "subapi" and run.served_by == run.model
    assert (run.input_tokens, run.output_tokens) == (1500, 300)
    assert run.cost_usd == (1500 * 4 + 300 * 20) / 1_000_000


def test_bad_json_or_cut_off_reply_is_an_error_not_a_record():
    bad = SubApiAgent(fake_client(lambda r: reply('{"intent": "nope"}'))).triage(MAIL)
    assert bad.result is None and bad.error.startswith("invalid record")
    cut = SubApiAgent(fake_client(lambda r: reply("{", finish_reason="length"))).triage(MAIL)
    assert cut.result is None and cut.error == "max_tokens"


def test_gateway_errors_are_recorded_against_the_mail():
    def limit(_):
        raise status_error(openai.RateLimitError, 429, "provider_rate_limit",
                           "Claude usage limit reached; resumes at 18:00.")

    run = SubApiAgent(fake_client(limit)).triage(MAIL)
    assert run.result is None
    assert run.error == "subapi 429 provider_rate_limit: Claude usage limit reached; resumes at 18:00."

    def cli_failed(_):
        raise status_error(openai.InternalServerError, 502, "provider_error", "The CLI failed.")

    assert "502 provider_error" in SubApiAgent(fake_client(cli_failed)).triage(MAIL).error


def test_eval_through_the_graph_on_subapi_scores_100_and_carries_the_caveat():
    cases = load_gold(DEFAULT_GOLD)
    by_body = {c.mail.body: c.gold for c in cases}

    def echo_gold(request):
        content = request["messages"][1]["content"]
        gold = next(g for body, g in by_body.items() if body in content)
        items = [LineItem(sku=i.sku, description=i.description, quantity=i.quantity, unit=None)
                 for i in gold.items]
        fields = gold.model_dump(exclude={"forbid_in_summary", "note", "items"})
        return reply(TriageResult(**fields, items=items, summary="ok").model_dump_json())

    report = run_eval(TriagePipeline(SubApiAgent(fake_client(echo_gold))), cases,
                      echo=lambda _: None)
    assert report.summary["overall"] == 1.0 and report.backend == "subapi"
    assert all(r.run.flags == [] for r in report.rows)
    assert "via SubAPI" in format_markdown(report) and "backend subapi" in format_report(report)


def test_auto_backend_falls_back_to_subapi_without_an_api_key(monkeypatch, capsys):
    for var in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "TRIAGE_BACKEND"):
        monkeypatch.delenv(var, raising=False)
    code = main(["eval", "--subapi-url", "http://127.0.0.1:9/v1", "--only", "w1-001"])
    err = capsys.readouterr().err
    assert code == 2
    assert "no API key, using SubAPI" in err and "SubAPI is not answering" in err


def test_cli_says_plainly_when_the_gateway_is_not_running(capsys):
    # Port 9 (discard) has nothing listening, so this never reaches a real gateway.
    code = main(["eval", "--backend", "subapi", "--subapi-url", "http://127.0.0.1:9/v1",
                 "--only", "w1-001"])
    assert code == 2
    assert "SubAPI is not answering" in capsys.readouterr().err
