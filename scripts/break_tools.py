"""Fault injection: break each tool ON PURPOSE and check the harness copes.

Run:  uv run python scripts/break_tools.py            # tool-level checks (free, no network)
      uv run python scripts/break_tools.py --agent fetch   # full agent run with fetch_page dead
      uv run python scripts/break_tools.py --agent search  # full agent run with web_search dead

We replace the outside world (DuckDuckGo, the web) with fakes that time out, refuse to
connect, return garbage or return nothing, then look at what the MODEL would receive.
Every check asserts three things: nothing crashed, the error is something the model can
act on (error_type + hint, no stack trace), and retries happened only when they should.
"""

import argparse
import json
import sys
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
from ddgs.exceptions import DDGSException, RatelimitException, TimeoutException

from research_agent.tools import ToolContext, run_tool, retry

GOOD_HTML = "<html><body><article><h1>Title</h1>" + "<p>Real readable article text. " * 30 + "</p></article></body></html>"
REQ = httpx.Request("GET", "https://example.com/page")


# --- fakes ---------------------------------------------------------------------------------
class Script:
    """Plays back a list of behaviours, one per call: an exception to raise or a value to return."""

    def __init__(self, *steps):
        self.steps, self.calls = list(steps), 0

    def __call__(self, *a, **kw):
        step = self.steps[min(self.calls, len(self.steps) - 1)]  # last step repeats
        self.calls += 1
        if isinstance(step, Exception):
            raise step
        return step


def fake_ddgs(script: Script):
    class FakeDDGS:
        def __init__(self, *a, **kw): ...
        def text(self, *a, **kw): return script()
    return FakeDDGS


def resp(status: int, text: str = GOOD_HTML, content: bytes | None = None) -> httpx.Response:
    if content is not None:
        return httpx.Response(status, content=content, request=REQ)
    return httpx.Response(status, text=text, request=REQ)


# --- checks --------------------------------------------------------------------------------
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, result: dict, *, error_type: str | None = None, calls: Script | None = None,
          expect_calls: int | None = None, ok=lambda r: True) -> None:
    problems = []
    blob = json.dumps(result)
    if "Traceback" in blob or 'File "' in blob:
        problems.append("stack trace leaked to the model")
    if error_type:
        if result.get("error_type") != error_type:
            problems.append(f"error_type={result.get('error_type')!r}, want {error_type!r}")
        if not result.get("hint"):
            problems.append("no hint for the model")
    elif "error" in result:
        problems.append(f"unexpected error: {result['error']}")
    if calls is not None and expect_calls is not None and calls.calls != expect_calls:
        problems.append(f"{calls.calls} attempts, want {expect_calls}")
    if not ok(result):
        problems.append("result content check failed")
    detail = "; ".join(problems) or (result.get("error") or result.get("note") or "ok")
    RESULTS.append((name, not problems, detail))


def ctx() -> ToolContext:
    return ToolContext(max_pages=3, min_domains=1)


def run_search(script: Script, **args) -> dict:
    with mock.patch("research_agent.tools.search.DDGS", fake_ddgs(script)):
        return run_tool("web_search", {"query": "test query", **args}, ctx())


def run_fetch(script: Script, url: str = "https://example.com/page") -> dict:
    with mock.patch("research_agent.tools.fetch.httpx.get", script):
        return run_tool("fetch_page", {"url": url}, ctx())


def tool_checks() -> None:
    # 1. KILL the tool: every call fails
    s = Script(TimeoutException("timed out"))
    check("search: engine always times out", run_search(s), error_type="timeout", calls=s, expect_calls=3)
    s = Script(RatelimitException("202 Ratelimit"))
    check("search: always rate-limited", run_search(s), error_type="rate_limited", calls=s, expect_calls=3)
    s = Script(httpx.ConnectError("connection refused"))
    check("fetch: site refuses connection", run_fetch(s), error_type="network", calls=s, expect_calls=3)
    s = Script(httpx.ReadTimeout("read timed out"))
    check("fetch: site always times out", run_fetch(s), error_type="timeout", calls=s, expect_calls=3)

    # 2. FLAKY: fails, then works -> retry should hide the failure from the model
    s = Script(DDGSException("No results found."), [{"href": "https://ok.example.com", "title": "t", "body": "b"}])
    check("search: false 'no results' then ok", run_search(s), calls=s, expect_calls=2,
          ok=lambda r: len(r["results"]) == 1)
    s = Script(resp(503), resp(200))
    check("fetch: 503 then 200", run_fetch(s), calls=s, expect_calls=2, ok=lambda r: "text" in r)

    # 3. NOT worth retrying: fail fast
    s = Script(resp(404))
    check("fetch: 404 is not retried", run_fetch(s), error_type="http_error", calls=s, expect_calls=1)
    s = Script(resp(403))
    check("fetch: 403 blocked", run_fetch(s), error_type="http_error", calls=s, expect_calls=1)

    # 4. MALFORMED data
    junk = [None, "not a dict", {"href": "/go/v1/relative-link"}, {"href": "https://bing.com/aclick?x"},
            {"href": 123}, {"href": "https://ok.example.com/a", "title": None, "body": None}]
    s = Script(junk)
    check("search: malformed results filtered", run_search(s),
          ok=lambda r: [x["url"] for x in r["results"]] == ["https://ok.example.com/a"])
    s = Script(resp(200, content=bytes(range(256)) * 20))
    check("fetch: binary garbage", run_fetch(s), error_type="no_content")
    s = Script(resp(200, content=b"x" * 6_000_000))
    check("fetch: 6 MB download refused", run_fetch(s), error_type="no_content")

    # 5. EMPTY results
    s = Script([])
    check("search: always empty", run_search(s), calls=s, expect_calls=3,
          ok=lambda r: r["results"] == [] and "hint" in r)
    s = Script(resp(200, text="<html><body></body></html>"))
    check("fetch: empty page", run_fetch(s), error_type="no_content")

    # 6. BAD ARGUMENTS from the model (validated before the tool runs - no network needed)
    bad = [
        ("web_search", {"query": ""}),
        ("web_search", {"query": "ok query", "max_results": 50}),
        ("web_search", {"query": "ok query", "max_results": "five"}),
        ("web_search", {"q": "wrong field name"}),
        ("fetch_page", {"url": "/go/v1/relative-link"}),
        ("fetch_page", {"url": "ftp://example.com/file"}),
        ("fetch_page", {}),
        ("write_report", {"title": "T", "markdown": "Some findings here [1].",
                          "sources": [{"id": 1, "url": "https://a.com"}, {"id": 1, "url": "https://b.com"}]}),
        ("write_report", {"title": "T", "markdown": "Some findings here [1].", "sources": [{"url": "https://a.com"}]}),
        ("web_search", "not an object"),
    ]
    for tool, args in bad:
        check(f"args: {tool} {json.dumps(args)[:45]}", run_tool(tool, args, ctx()), error_type="invalid_arguments")
    check("args: unknown tool", run_tool("delete_files", {}, ctx()), error_type="unknown_tool")

    # 7. A BUG inside a tool: must not crash the run or leak a stack trace
    with mock.patch("research_agent.tools.fetch.trafilatura.extract", side_effect=RuntimeError("parser exploded")):
        check("fetch: parser crashes", run_fetch(Script(resp(200))), error_type="internal_error")


def agent_run(which: str) -> None:
    """Full agent run with one tool dead. Costs one real run (~$0.05-0.15)."""
    from research_agent.graph_agent import run_research

    dead = Script(httpx.ConnectError("injected failure: tool is down"))
    target = "research_agent.tools.fetch.httpx.get" if which == "fetch" else "research_agent.tools.search.DDGS"
    patch = dead if which == "fetch" else fake_ddgs(Script(TimeoutException("injected failure: search is down")))
    print(f"*** Fault injection: {which} is DOWN for the whole run ***")
    with mock.patch(target, patch):
        s = run_research("What is the latest stable version of PostgreSQL and when was it released?")
    print(f"\nRESULT: stop={s['stop_reason']} steps={s['steps']} tool_errors={s['tool_errors']} "
          f"cost=${s['cost_usd']:.3f}")
    print("Expected: the run ends cleanly (no crash) with an honest 'could not verify' report or a clear stop reason.")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--agent", choices=["fetch", "search"], help="also run the real agent with this tool dead")
    a = p.parse_args()

    with mock.patch.object(retry.time, "sleep", lambda s: None):  # don't actually wait between retries
        tool_checks()
    width = max(len(n) for n, _, _ in RESULTS)
    for name, passed, detail in RESULTS:
        print(f"{'PASS' if passed else 'FAIL'}  {name:<{width}}  {detail[:90]}")
    n_ok = sum(p for _, p, _ in RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} fault-injection checks passed")

    if a.agent:
        print()
        agent_run(a.agent)
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
