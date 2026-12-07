"""Offline tests for the harness guards: budgets, loop detection, circuit breaker, partial reports.

Run:  uv run python scripts/test_guards.py

A SCRIPTED fake model drives the REAL LangGraph agent - it misbehaves on purpose (repeats
itself, never stops, burns money, crashes) so we can check each guard fires and the run
still ends cleanly with a report. DuckDuckGo and the web are faked too: no API key, no
network, no cost. Reports and traces go to a temp folder.
"""

import dataclasses
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import anthropic
import httpx
from langchain_core.messages import AIMessage

from research_agent import graph_agent, tracing
from research_agent.config import settings
from research_agent.tools import report, retry
from research_agent.tracing import Tracer, load_trace

TMP = Path(tempfile.mkdtemp(prefix="guard-tests-"))
HTML = "<html><body><article><h1>Page</h1>" + "<p>Useful facts about the topic. " * 30 + "</p></article></body></html>"


# --- fakes -------------------------------------------------------------------------------
def ai(tool: str | None = None, args: dict | None = None, *, tokens_in: int = 2000, text: str = "") -> AIMessage:
    calls = [{"name": tool, "args": args or {}, "id": f"toolu_{id(args)}", "type": "tool_call"}] if tool else []
    return AIMessage(content=text, tool_calls=calls,
                     usage_metadata={"input_tokens": tokens_in, "output_tokens": 100, "total_tokens": tokens_in + 100},
                     response_metadata={"stop_reason": "tool_use" if tool else "end_turn"})


class FakeLLM:
    """behaviour(step) -> AIMessage, or raises. Counts its calls."""

    def __init__(self, behaviour):
        self.behaviour, self.calls = behaviour, 0

    def invoke(self, messages):
        self.calls += 1
        return self.behaviour(self.calls)


class FakeDDGS:
    def __init__(self, *a, **kw): ...

    def text(self, query, max_results=5):
        return [{"href": f"https://site{i}.example.com/{abs(hash(query)) % 1000}", "title": f"Result {i}",
                 "body": "snippet"} for i in range(1, 4)]


def ok_get(url, **kw):
    return httpx.Response(200, text=HTML, request=httpx.Request("GET", url))


def dead_get(url, **kw):
    dead_get.calls += 1
    raise httpx.ConnectError("injected: network down")


dead_get.calls = 0

PARTIAL_MD = "**Partial report** - research stopped early. Insufficient evidence for a full answer [1]."


def run(name: str, model, final_model=None, *, get=ok_get, confirm=None, **overrides) -> tuple[dict, list[dict], str]:
    """Run the real graph with fakes. Returns (summary, trace events, report text)."""
    # Pin the model: the cost-cap scenario's numbers assume Sonnet 5.5 prices, whatever .env says.
    s = dataclasses.replace(settings, **{"model": "claude-sonnet-5-5", **overrides})
    tracer = Tracer(name, s.model, test=name)
    ctx = graph_agent.RunContext(llm=model, llm_final=final_model or model, tracer=tracer, confirm=confirm)
    with mock.patch.object(graph_agent, "settings", s), \
            mock.patch("research_agent.tools.search.DDGS", FakeDDGS), \
            mock.patch("research_agent.tools.fetch.httpx.get", get), \
            mock.patch.object(retry.time, "sleep", lambda _: None):
        summary = graph_agent.run_research(name, ctx)
    text = Path(summary["report_path"]).read_text(encoding="utf-8") if summary["report_path"] else ""
    return summary, load_trace(summary["trace_path"]), text


def guards_fired(events) -> list[str]:
    return [e["kind"] for e in events if e["event"] == "guard"]


RESULTS = []


def expect(name: str, conditions: dict[str, bool]) -> None:
    failed = [k for k, ok in conditions.items() if not ok]
    RESULTS.append((name, not failed, "; ".join(failed) or "ok"))


# --- scenarios ---------------------------------------------------------------------------
def happy_path():
    def b(step):
        return [ai("web_search", {"query": "topic"}),
                ai("fetch_page", {"url": "https://a.example.com/1"}),
                ai("fetch_page", {"url": "https://b.example.org/2"}),
                ai("fetch_page", {"url": "https://c.example.net/3"}),
                ai("write_report", {"title": "T", "markdown": "Answer [1][2][3].", "sources": [
                    {"id": 1, "url": "https://a.example.com/1"}, {"id": 2, "url": "https://b.example.org/2"},
                    {"id": 3, "url": "https://c.example.net/3"}]})][step - 1]
    s, ev, _ = run("happy path", FakeLLM(b))
    expect("happy path: guards stay out of the way", {
        "stop=report_saved": s["stop_reason"] == "report_saved", "not partial": not s["partial"],
        "no guard fired": guards_fired(ev) == []})


def loop_detection():
    final = FakeLLM(lambda _: ai("write_report", {"title": "T", "markdown": PARTIAL_MD + " no pages", "sources": []}))
    s, ev, text = run("loop", FakeLLM(lambda _: ai("web_search", {"query": "Same   Query"})), final)
    kinds = guards_fired(ev)
    searches = [e for e in ev if e["event"] == "tool_call" and e["tool"] == "web_search"]
    expect("loop: same search repeated -> refused, then stopped", {
        "stop=loop_detected": s["stop_reason"] == "loop_detected",
        "3 repeats refused": kinds.count("repeated_call") == 3,
        "search really ran once": sum(not e["is_error"] for e in searches) == 1,
        "partial report saved": s["partial"] and "Partial report" in text,
        "wrap-up model called once": final.calls == 1})


def cost_cap():
    def b(step):  # 100k input tokens per call ~ $0.20 at Sonnet prices. After call 2 we have spent
        # $0.41 and the next call would cost ~$0.21 more -> over $0.50, so stop BEFORE making it.
        return ai("fetch_page", {"url": f"https://site{step}.example.com/page"}, tokens_in=100_000)
    final = FakeLLM(lambda _: ai(text="I'd rather keep researching."))  # ignores the wrap-up order
    s, ev, text = run("cost cap", FakeLLM(b), final, max_cost_usd=0.50, max_context_tokens=0)
    expect("cost cap: stops before crossing $0.50, code saves partial", {
        "stop=max_cost": s["stop_reason"] == "max_cost",
        "stopped after 2 calls (+1 wrap-up)": s["steps"] == 3,
        "overshoot <= one call": s["cost_usd"] <= 0.50 + 0.21,
        "report written by code": "partial_report_by_code" in guards_fired(ev),
        "pages listed in it": "site1.example.com" in text and "site2.example.com" in text})


def context_cap():
    def b(step):  # the context grows by 15k tokens per step -> passes 60k after step 4
        return ai("web_search", {"query": f"query number {step}"}, tokens_in=15_000 * step)
    final = FakeLLM(lambda _: ai("write_report", {"title": "T", "markdown": PARTIAL_MD, "sources": []}))
    s, ev, text = run("context cap", FakeLLM(b), final, max_context_tokens=60_000, max_cost_usd=0)
    expect("context cap: long run wrapped up, history never edited", {
        "stop=context_full": s["stop_reason"] == "context_full",
        "4 steps + 1 wrap-up": s["steps"] == 5,
        "partial report saved": s["partial"] and "Partial report" in text})


def step_cap():
    def b(step):
        return ai("web_search", {"query": f"query number {step}"})  # never repeats, never finishes
    final = FakeLLM(lambda _: ai("write_report", {"title": "T", "markdown": PARTIAL_MD, "sources": []}))
    s, ev, text = run("step cap", FakeLLM(b), final, max_steps=6)
    expect("step cap: stops at max_steps with a partial report", {
        "stop=max_steps": s["stop_reason"] == "max_steps", "6 steps + 1 wrap-up": s["steps"] == 7,
        "partial report saved": s["partial"] and "Partial report" in text})


def circuit_breaker():
    dead_get.calls = 0
    def b(step):
        if step <= 5:
            return ai("fetch_page", {"url": f"https://site{step}.example.com/page"})
        return ai("write_report", {"title": "T", "markdown": "Insufficient evidence: fetching failed.", "sources": []})
    s, ev, _ = run("breaker", FakeLLM(b), get=dead_get)
    fetch_errors = [e["result"].get("error_type") for e in ev if e["event"] == "tool_call" and e["tool"] == "fetch_page"]
    expect("breaker: fetch switched off after 3 failures in a row", {
        "tripped once": guards_fired(ev).count("breaker_tripped") == 1,
        "calls 4-5 short-circuited": fetch_errors[3:] == ["tool_unavailable"] * 2,
        "network hit only 3 calls x 3 retries": dead_get.calls == 9,
        "run still ends with a report": s["stop_reason"] == "report_saved"})


def confirm_before_write():
    report = ai("write_report", {"title": "T", "markdown": "Insufficient evidence for this.", "sources": []})
    asked = []
    s, ev, _ = run("confirm yes", FakeLLM(lambda _: report), confirm=lambda *a: asked.append(a) or True)
    expect("confirm: user says yes -> report saved", {
        "asked once": len(asked) == 1, "stop=report_saved": s["stop_reason"] == "report_saved"})
    model = FakeLLM(lambda _: report)
    s, ev, _ = run("confirm no", model, confirm=lambda *a: False)
    expect("confirm: user says no -> nothing written, run ends", {
        "stop=user_declined": s["stop_reason"] == "user_declined", "no file": s["report_path"] is None,
        "model not called again": model.calls == 1})


def api_crash():
    def b(step):
        if step == 1:
            return ai("fetch_page", {"url": "https://kept.example.com/evidence"})
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com"))
    s, ev, text = run("api crash", FakeLLM(b))
    expect("API down mid-run: gathered pages still saved", {
        "stop=error": s["stop_reason"].startswith("error"),
        "partial report saved": s["partial"],
        "page kept": "kept.example.com/evidence" in text})


def main():
    with mock.patch.object(report, "OUTPUT_DIR", TMP / "outputs"), mock.patch.object(tracing, "TRACE_DIR", TMP / "traces"):
        for scenario in (happy_path, loop_detection, cost_cap, context_cap, step_cap, circuit_breaker,
                         confirm_before_write, api_crash):
            scenario()
    print("\n" + "=" * 90)
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name:<58} {detail}")
    n = sum(ok for _, ok, _ in RESULTS)
    print(f"\n{n}/{len(RESULTS)} guard scenarios passed   (reports/traces in {TMP})")
    sys.exit(0 if n == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
