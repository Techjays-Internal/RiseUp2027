"""M08-T02: LibCST patcher, config edits, parse= mappings, branch commits."""

from __future__ import annotations

import asyncio
import difflib
import importlib.util
import sys
from pathlib import Path

import pytest

from telltale_core.manifest import load_manifest
from telltale_scanner.discovery.snapshot import resolve
from telltale_scanner.patch import config_edits, git_ops, parse_map
from telltale_scanner.patch.apply import apply_plan
from telltale_scanner.patch.cst_edits import FileEdits, patch_source
from telltale_scanner.patch.locate import function_in_file
from telltale_scanner.testing import git, plan_for
from telltale_scanner.verify.ast_check import changed_files as changed_files_between
from telltale_scanner.writer import MANIFEST_FILE, build_manifest

pytestmark = pytest.mark.usefixtures("quiet_sdk", "no_claude")
OTLP = "http://localhost:4318"


def _patched(golden_git, work_dir: Path, name: str = "custom_loop"):
    repo = golden_git(name)
    res, plan = plan_for(repo, work_dir)
    manifest = build_manifest(res.state["repo_id"], res.repo_model["session_source"], res.endpoints)
    snap = Path(res.state["snapshot_dir"])
    out = apply_plan(snap, work_dir / "patched", plan["steps"], manifest, otlp_endpoint=OTLP)
    return repo, snap, plan, manifest, out


def test_M08_T02_G1_patched_files_keep_formatting_insertions_only(golden_git, work_dir) -> None:
    _, snap, _, _, out = _patched(golden_git, work_dir)
    py = [p for p in out["patches"] if p["file"].endswith(".py")]
    assert {p["file"] for p in py} == {
        "taskrunner/loop.py",
        "taskrunner/fallback.py",
        "taskrunner/notes.py",
        "taskrunner/llmclient/client.py",
    }
    for p in py:
        before = (snap / p["file"]).read_text(encoding="utf-8").splitlines(keepends=True)
        after = (Path(out["dir"]) / p["file"]).read_text(encoding="utf-8").splitlines(keepends=True)
        ops = difflib.SequenceMatcher(a=before, b=after, autojunk=False).get_opcodes()
        assert {tag for tag, *_ in ops} <= {"equal", "insert"}, p["file"]
        assert p["removed_lines"] == 0
        inserted = [
            ln.strip() for tag, _, _, j1, j2 in ops if tag == "insert" for ln in after[j1:j2]
        ]
        allowed = ("import telltale", "telltale.init()")
        assert all(ln in allowed or ln.startswith("@telltale.capture(") for ln in inserted)
    # comments and docstrings are byte-identical
    loop = (Path(out["dir"]) / "taskrunner/loop.py").read_text(encoding="utf-8")
    assert '"""The agent loop: ask the planner, run the chosen tool, repeat."""' in loop


SAMPLE = '''"""Sample module."""

import functools  # keep this comment


def deco(fn):
    @functools.wraps(fn)
    def inner(*a, **kw):
        return ("wrapped", fn(*a, **kw))
    return inner


class Agent:
    """An agent."""

    async def ask(self, prompt: str) -> str:  # async method
        return prompt.upper()

    @staticmethod
    def tool(x: int) -> int:
        return x * 2

    class Inner:
        def deep(self) -> int:
            return 7


async def stream(n: int):
    for i in range(n):
        yield i


@deco
def wrapped(x: int) -> int:
    return x + 1
'''


def _load(tmp_path: Path, source: str, name: str):
    path = tmp_path / f"{name}.py"
    path.write_text(source, encoding="utf-8")
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _edits() -> FileEdits:
    e = FileEdits()
    for q, k in (
        ("Agent.ask", "llm"),
        ("Agent.tool", "tool"),
        ("Agent.Inner.deep", "tool"),
        ("stream", "llm"),
        ("wrapped", "tool"),
    ):
        e.decorators[q] = {"endpoint": f"ep_{abs(hash(q)) % 999999:06d}", "kind": k, "parse": None}
    return e


def test_M08_T02_G2_async_functions_and_methods_decorated(tmp_path: Path) -> None:
    new, applied = patch_source(SAMPLE, _edits())
    assert sorted(a for a in applied if a.startswith("decorator:")) == [
        "decorator:Agent.Inner.deep",
        "decorator:Agent.ask",
        "decorator:Agent.tool",
        "decorator:stream",
        "decorator:wrapped",
    ]
    assert "import telltale\n" in new and "import functools  # keep this comment\n" in new
    # decorator sits directly above the def, at the def's indentation
    assert '    @telltale.capture(endpoint="' in new.split("async def ask")[0].splitlines()[-2]
    # below @staticmethod: wrapping the descriptor would change how the method binds
    assert new.split("def tool")[0].splitlines()[-3] == "    @staticmethod"
    assert "    @telltale.capture(" in new.split("def tool")[0].splitlines()[-2]
    assert "        @telltale.capture(" in new.split("def deep")[0].splitlines()[-2]
    mod = _load(tmp_path, new, "m08_t02_g2")
    import inspect

    assert inspect.iscoroutinefunction(mod.Agent.ask)
    assert asyncio.run(mod.Agent().ask("hi")) == "HI"
    assert mod.Agent.tool(4) == 8 and mod.Agent().tool(4) == 8
    assert mod.Agent.Inner().deep() == 7
    assert inspect.isasyncgenfunction(mod.stream)

    async def collect():
        return [i async for i in mod.stream(3)]

    assert asyncio.run(collect()) == [0, 1, 2]


def test_M08_T02_G3_rerun_on_patched_repo_is_zero_diff(golden_git, work_dir) -> None:
    _, _, plan, manifest, out = _patched(golden_git, work_dir)
    first = Path(out["dir"])
    again = apply_plan(first, work_dir / "again", plan["steps"], manifest, otlp_endpoint=OTLP)
    py_or_cfg = [p for p in again["patches"] if p["file"] != MANIFEST_FILE]
    assert py_or_cfg == []
    assert changed_files_between(first, Path(again["dir"])) in ([], [MANIFEST_FILE])
    # the manifest content is equal too (same endpoints and parsers)
    assert load_manifest(first / MANIFEST_FILE) == load_manifest(Path(again["dir"]) / MANIFEST_FILE)
    # and patch_source itself is idempotent
    new, _ = patch_source(SAMPLE, _edits())
    assert patch_source(new, _edits()) == (new, [])


def test_M08_T02_B1_existing_decorator_stays_inner_behaviour_unchanged(tmp_path: Path) -> None:
    before = _load(tmp_path, SAMPLE, "m08_t02_b1_before")
    new, _ = patch_source(SAMPLE, _edits())
    lines = new.splitlines()
    i = next(n for n, ln in enumerate(lines) if ln.startswith("def wrapped"))
    assert lines[i - 2].startswith("@telltale.capture(") and lines[i - 1] == "@deco"
    after = _load(tmp_path, new, "m08_t02_b1_after")
    assert before.wrapped(1) == after.wrapped(1) == ("wrapped", 2)
    assert after.wrapped.__name__ == "wrapped"


def test_M08_T02_B2_dirty_working_tree_refused(golden_git) -> None:
    repo = golden_git("custom_loop")
    (repo / "taskrunner/notes.py").write_text("# local edit\n", encoding="utf-8")
    (repo / "scratch.txt").write_text("untracked files are fine\n", encoding="utf-8")
    ref = resolve(repo, "HEAD")
    with pytest.raises(git_ops.GitError) as err:
        git_ops.require_clean(ref)
    assert "uncommitted changes (taskrunner/notes.py)" in str(err.value)
    assert "commit or stash" in str(err.value)
    git(repo, "checkout", "--", "taskrunner/notes.py")
    git_ops.require_clean(ref)  # untracked file alone does not count


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        # requirements.txt installed by the Dockerfile → that's where deps go
        (
            {
                "pyproject.toml": '[project]\nname = "x"\ndependencies = ["requests"]\n',
                "requirements.txt": "requests==2.32.3\n",
                "Dockerfile": "FROM python:3.12\nRUN pip install -r requirements.txt\n",
            },
            "requirements.txt",
        ),
        # requirements.txt compiled from pyproject → edit the source (pyproject)
        (
            {
                "pyproject.toml": '[project]\nname = "x"\ndependencies = [\n    "requests",\n]\n',
                "requirements.txt": "# This file was autogenerated by uv via the following "
                "command:\n#    uv pip compile pyproject.toml\nrequests==2.32.3\n",
            },
            "pyproject.toml",
        ),
        # both present, nothing installs from requirements.txt → pyproject
        (
            {
                "pyproject.toml": '[project]\nname = "x"\ndependencies = ["requests"]\n',
                "requirements.txt": "requests\n",
            },
            "pyproject.toml",
        ),
        # pyproject without [project] dependencies (e.g. poetry-less tool config) → requirements
        (
            {
                "pyproject.toml": "[tool.ruff]\nline-length = 100\n",
                "requirements.txt": "requests\n",
            },
            "requirements.txt",
        ),
    ],
)
def test_M08_T02_B3_dependency_goes_where_project_installs_from(
    tmp_path: Path, files: dict[str, str], expected: str
) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    assert config_edits.add_dependency(tmp_path) == expected
    edited = (tmp_path / expected).read_text(encoding="utf-8")
    assert "telltale-sdk>=0.1" in edited
    other = "requirements.txt" if expected == "pyproject.toml" else "pyproject.toml"
    assert (tmp_path / other).read_text(encoding="utf-8") == files[other]
    assert config_edits.add_dependency(tmp_path) is None  # idempotent


def test_M08_T02_extra_branch_commit_never_touches_current_branch(golden_git, work_dir) -> None:
    repo, _, _, _, out = _patched(golden_git, work_dir)
    head = git(repo, "rev-parse", "HEAD").strip()
    current = git(repo, "symbolic-ref", "--short", "HEAD").strip()
    ref = resolve(repo, "HEAD")
    files = [p["file"] for p in out["patches"]]
    sha = git_ops.commit_files(
        ref,
        head,
        Path(out["dir"]),
        files,
        "telltale: instrument 3 endpoints (scan sc_t)",
        git_ops.branch_name("sc_t"),
    )
    assert git(repo, "rev-parse", "HEAD").strip() == head
    assert git(repo, "symbolic-ref", "--short", "HEAD").strip() == current
    assert git(repo, "status", "--porcelain").strip() == ""
    assert git(repo, "rev-parse", "telltale/instrument-sc_t").strip() == sha
    shown = git(repo, "show", "--stat", "--format=%s", sha)
    assert "telltale: instrument 3 endpoints (scan sc_t)" in shown
    assert "taskrunner/notes.py" in shown and MANIFEST_FILE in shown
    with pytest.raises(git_ops.GitError, match="already exists"):
        git_ops.commit_files(
            ref, head, Path(out["dir"]), files, "again", "telltale/instrument-sc_t"
        )


def test_M08_T02_extra_parse_mapping_validated_against_sample(golden_git, work_dir) -> None:
    """Rule mapping for the custom client; LLM paths that don't resolve are dropped."""
    _, _, _, _, out = _patched(golden_git, work_dir)
    assert out["parsers"] == {"local_generate": {"input": "args.prompt", "output": "result"}}
    patched = Path(out["dir"])
    m = load_manifest(patched / MANIFEST_FILE)
    assert m.parsers["local_generate"].input == "args.prompt"
    fn = function_in_file(patched / "taskrunner/fallback.py", "local_generate")
    assert fn is not None and "telltale.capture" in fn.decorators
    kept, errors = parse_map.validate(
        {"output": "result", "input_tokens": "result.usage.in_tok", "model": "args.nope"},
        {"completion": "x", "usage": {"in_tok": 3}},
        {"prompt": "p"},
        True,
    )
    assert kept == {"output": "result", "input_tokens": "result.usage.in_tok"}
    assert any("args.nope" in e for e in errors)


def test_M08_T02_extra_llm_parse_suggestions_are_validated(golden_git, work_dir, fake_claude):
    from telltale_scanner.naming.budget import LLMRunner

    repo = golden_git("custom_loop")
    fn = function_in_file(repo / "taskrunner/fallback.py", "local_generate")
    step = {"endpoint_id": "ep_x", "symbol": "local_generate"}
    runner = LLMRunner(model="claude-code/haiku", budget_usd=1.0, timeout_s=30)
    parsers, records = parse_map.generate([(step, fn, repo / "taskrunner/fallback.py")], runner)
    rec = records[0]
    assert rec["source"] == "rule+llm"
    # local_generate returns str, so result.usage.in_tok can't resolve; no `provider` param
    assert rec["kept"] == {"input": "args.prompt", "output": "result"}
    assert any("result.usage.in_tok" in e for e in rec["dropped"])
    assert any("args.provider" in e for e in rec["dropped"])
    assert parsers["local_generate"].output == "result"
