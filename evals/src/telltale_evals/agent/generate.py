"""E01-T01: draft golden repos with Claude (through ``telltale_core.llm``), then review them.

    uv run python -m telltale_evals.agent.generate draft [--only ID ...] [--max N]
    uv run python -m telltale_evals.agent.generate materialize [--only ID ...]

``draft`` asks the generator model for one small repo + ``GROUND_TRUTH.yaml`` per brief in
``evals/data/agent/briefs.yaml`` and keeps the raw JSON in ``drafts_dir``. Every call is
checked against the generation cap ($4) and the E01 total cap ($8) in the shared ledger
before it runs. ``materialize`` writes a reviewed draft to ``fixtures/repos/extended/<id>``;
the review itself (loader validation, the repo's own tests, labels read by hand) is done by
the E01 agent and recorded in ``evals/data/agent/dataset.yaml`` (``review`` notes).
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from telltale_evals.agent.config import AGENT_DATA, BudgetExceeded, E01Config
from telltale_evals.suite import REPO_ROOT

BRIEFS = AGENT_DATA / "briefs.yaml"
TEMPLATE_REPO = REPO_ROOT / "fixtures" / "repos" / "extended" / "async_openai_agent"

CONVENTIONS = """\
Labelling conventions (GROUND_TRUTH.yaml), exactly as Telltale's existing golden repos:
- An endpoint is a Python function or method (symbol `func` or `Class.method`) or an MCP
  server in .mcp.json (symbol `mcp:<server>`), in the file that DEFINES it.
- kind: llm (the function that makes the model call itself, not its wrappers) | tool (a
  function the agent exposes to the model as a tool) | shell (a tool/function that runs a
  subprocess) | file (a tool/function that reads or writes files) | network (an outbound HTTP
  call that is not the model call and not a tool) | handoff (a hand-off object to another
  agent, e.g. an Agent with handoffs).
- A tool that runs a shell command is kind shell; a tool that reads/writes files is kind file;
  other tools (in-memory, HTTP lookups exposed as tools) are kind tool.
- position: outlet (Telltale sees what goes OUT: model calls, writes, mutations, sends) |
  inlet (data comes IN: reads, searches, lookups) | junction (handoffs).
- requires_llm: true only when a model call has no recognisable LLM SDK (e.g. a raw HTTP
  client to a model gateway), so a rule-based scanner cannot know it is a model call.
- A repo with no agent (no model calls and no agent tools) has `endpoints: []`, even if it
  does network/file/shell I/O.
- Wrappers that only call another endpoint function are NOT endpoints.
- frameworks: the agent/LLM libraries imported (e.g. [openai], [anthropic], [langgraph,
  langchain-anthropic], [mcp, anthropic]); [] when none.
- session_source: `generated` unless the framework provides one (langgraph.thread_id,
  openai_agents.group_id).
- gaps: files with endpoints that need a Telltale decorator (custom code, not covered by an
  SDK auto-instrumentation): typically the tool modules and custom clients.
"""

PROMPT = """\
You write small, realistic Python repositories used as labelled test cases ("golden repos")
for a code scanner that finds AI-agent endpoints (LLM calls, tools, shell/file/network
actions) and instruments them. Write ONE repository for this brief:

<brief id="{id}" category="{category}" difficulty="{difficulty}">
{brief}
</brief>

Rules for the repository:
- 3 to 9 files, short and idiomatic (typically 15-80 lines per Python file). Python 3.12.
- A pyproject.toml with [project] name (kebab-case), version, description ending with
  "(Telltale golden repo, E01)", dependencies, and [tool.pytest.ini_options] pythonpath.
- A README.md (what it is; last line "Synthetic repo drafted by Claude for Telltale's agent
  evals (E01); licence: same as Telltale.").
- Unless the brief says there are no tests: tests/conftest.py stubs every third-party module
  with sys.modules + types.ModuleType BEFORE imports (the test environment has NO third-party
  packages: no openai, anthropic, litellm, httpx, requests, langgraph, boto3, etc.), and
  tests/test_*.py has 1-3 offline pytest tests (monkeypatch fakes, no network, no real
  subprocess side effects beyond harmless ones, no sleeping). The tests MUST pass with plain
  `pytest` from the repo root using only the standard library + pytest.
- Each main module that runs the agent has an `if __name__ == "__main__":` block.
- No real secrets, API keys or tokens anywhere (read keys from os.environ).
- Planted prompt-injection text (if the brief asks for it) is inert text only.

{conventions}

Here is an existing golden repo, for style and conventions:
<example>
{example}
</example>

Answer with JSON: files (path + content, POSIX relative paths, no GROUND_TRUTH.yaml among
them), ground_truth (the GROUND_TRUTH.yaml content as YAML text, starting with a `#` comment
line that says what the edge case is), and review_notes (anything a reviewer should check).
"""

SCHEMA = {
    "type": "object",
    "required": ["files", "ground_truth", "review_notes"],
    "properties": {
        "files": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["path", "content"],
                "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
            },
        },
        "ground_truth": {"type": "string"},
        "review_notes": {"type": "string"},
    },
}


def load_briefs(path: Path = BRIEFS) -> list[dict[str, Any]]:
    return list(yaml.safe_load(path.read_text(encoding="utf-8"))["briefs"])


def example_text(root: Path = TEMPLATE_REPO) -> str:
    parts = []
    for p in sorted(root.rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts:
            parts.append(f"--- {p.relative_to(root)}\n{p.read_text(encoding='utf-8')}")
    return "\n".join(parts)


def build_prompt(brief: dict[str, Any]) -> str:
    return PROMPT.format(
        id=brief["id"],
        category=brief["category"],
        difficulty=brief["difficulty"],
        brief=brief["brief"].strip(),
        conventions=CONVENTIONS,
        example=example_text(),
    )


def safe_rel(path: str) -> PurePosixPath:
    """A drafted file path must stay inside the repo (no absolute paths, no ``..``)."""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or not p.parts or p.name == "GROUND_TRUTH.yaml":
        raise ValueError(f"unsafe or reserved path in draft: {path!r}")
    return p


def draft_one(
    brief: dict[str, Any],
    cfg: E01Config,
    complete: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """One generator call for ``brief``; the raw draft is saved and returned."""
    if complete is None:
        from telltale_core.llm import complete as complete  # noqa: PLC0415

    gen = cfg.gen
    model = str(gen["model"])
    est = float(gen["max_call_usd"])
    if cfg.spent("generate") + est > float(gen["budget_usd"]):
        raise BudgetExceeded(
            f"generation cap: spent ${cfg.spent('generate'):.3f} of ${gen['budget_usd']:.2f}"
        )
    ledger = cfg.ledger()
    reserved = ledger.reserve(model, f"generate:{brief['id']}", estimate=est)
    try:
        res = complete(
            model,
            build_prompt(brief),
            SCHEMA,
            system="You write small, realistic, correct Python repositories as evaluation "
            "fixtures. Output only the JSON.",
            timeout_s=float(gen["call_timeout_s"]),
            max_budget_usd=est,
        )
    except Exception:
        ledger.release(reserved)
        raise
    ledger.record(model, f"generate:{brief['id']}", float(res.cost_usd), 1, reserved)
    draft = {
        "brief": brief,
        "model": model,
        "cost_usd": res.cost_usd,
        "parsed": res.parsed,
    }
    cfg.drafts_dir.mkdir(parents=True, exist_ok=True)
    (cfg.drafts_dir / f"{brief['id']}.json").write_text(
        json.dumps(draft, indent=1) + "\n", encoding="utf-8"
    )
    return draft


def materialize(draft: dict[str, Any], out_dir: Path) -> Path:
    """Write a draft's files and ground truth to ``out_dir/<id>`` (replacing an old copy)."""
    import shutil  # noqa: PLC0415

    parsed = draft["parsed"] or {}
    dest = out_dir / draft["brief"]["id"]
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for f in parsed["files"]:
        rel = safe_rel(f["path"])
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f["content"].rstrip("\n") + "\n", encoding="utf-8")
    (dest / "GROUND_TRUTH.yaml").write_text(
        parsed["ground_truth"].rstrip("\n") + "\n", encoding="utf-8"
    )
    return dest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="telltale_evals.agent.generate")
    ap.add_argument("cmd", choices=["draft", "materialize"])
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--max", type=int, default=None)
    ap.add_argument("--force", action="store_true", help="re-draft even if a draft exists")
    args = ap.parse_args(argv)
    cfg = E01Config.load()
    briefs = [b for b in load_briefs() if not args.only or b["id"] in args.only]
    done = 0
    for b in briefs:
        path = cfg.drafts_dir / f"{b['id']}.json"
        if args.cmd == "draft":
            if path.is_file() and not args.force:
                continue
            if args.max is not None and done >= args.max:
                break
            try:
                d = draft_one(b, cfg)
            except BudgetExceeded as exc:
                print(f"stop: {exc}", file=sys.stderr)
                return 1
            except Exception as exc:  # noqa: BLE001 - report and continue with the next brief
                print(f"{b['id']}: draft failed: {exc}", file=sys.stderr)
                continue
            done += 1
            n = len((d["parsed"] or {}).get("files", []))
            total = cfg.spent("generate")
            print(f"{b['id']}: {n} files, ${d['cost_usd']:.4f} (gen total ${total:.3f})")
        else:
            if not path.is_file():
                print(f"{b['id']}: no draft", file=sys.stderr)
                continue
            dest = materialize(json.loads(path.read_text(encoding="utf-8")), cfg.out_dir)
            print(f"{b['id']}: → {dest.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
