"""`make agent CASE=` knows every development case, for every agent.

Regression tests for a CP1 finding: only the five cases of the answer
key resolved, so `--arm A --case A2` or `H1` ended with exit code 2.
"""

import asyncio
import json
import pathlib
import sys

import pytest

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import snapshots
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.gathering.infrastructure import trace_files
from utility_driven_rag_agent.runtime import settings

CONFIG = settings.Settings(llm_model="test")
SEVENTEEN = [
    *("A1", "A2", "B1", "B2", "B3", "C1", "C2", "D1", "D2", "D3", "E1", "E2"),
    *("H1", "H2", "H3", "H4", "H5"),
]


def test_the_case_sets_are_the_twelve_the_five_and_both():
    golden = agent_cli.load_cases(CONFIG, agent_cli.GOLDEN)
    hard = agent_cli.load_cases(CONFIG, agent_cli.SEARCH_HARD)
    every = agent_cli.load_cases(CONFIG, agent_cli.ALL_CASES)

    assert (len(golden), len(hard)) == (12, 5)
    assert every == golden + hard
    assert [case.case_id for case in every] == SEVENTEEN
    assert agent_cli.load_cases(CONFIG) == every


def test_every_development_case_is_found_by_its_id():
    for case in agent_cli.load_cases(CONFIG):
        assert agent_cli.find_case(CONFIG, case.case_id) == case
    assert agent_cli.find_case(CONFIG, "ZZ") is None


def test_the_five_answer_key_cases_still_mean_the_same_run():
    key_path = agent_cli.in_repo(CONFIG.mailbox_path).parent / "answer_key.json"
    key = json.loads(key_path.read_text("utf-8"))

    assert len(key["cases"]) == 5
    for old in key["cases"]:
        case = agent_cli.find_case(CONFIG, old["case_id"])
        assert case is not None
        assert (case.trigger_id, case.goal, case.as_of) == (
            old["trigger_id"],
            old["goal"],
            old["as_of"],
        )


class Recorder:
    """An agent that only remembers what it was asked."""

    def __init__(self) -> None:
        self.asked: list[gathering_service.RunRequest] = []

    async def gather(
        self, request: gathering_service.RunRequest
    ) -> gathering_service.RunOutcome:
        self.asked.append(request)
        return gathering_service.RunOutcome(
            brief=briefs.Brief(
                situation="Nothing to add.",
                evidence=[],
                conflicts=[],
                gaps=[],
                uncertain=[],
            ),
            stop_reason=briefs.StopReason.FINISHED,
            stop_detail="",
            model="fake-model",
            steps=[],
            returned_ids=[],
            seconds=0.1,
        )


@pytest.fixture(scope="module")
def mailbox() -> jsonl_mailbox.JsonlMailbox:
    return jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(CONFIG.mailbox_path))


def _main(monkeypatch: pytest.MonkeyPatch, *arguments: str) -> object:
    """Runs `make agent` with these arguments and returns its exit code."""
    monkeypatch.setattr(sys, "argv", ["agent", *arguments])
    with pytest.raises(SystemExit) as stopped:
        agent_cli.main()
    return stopped.value.code


@pytest.mark.parametrize(
    ("mode", "built_as"),
    [
        (("--arm", "A"), (None, "A")),
        (("--agent", "baseline"), ("baseline", None)),
        (("--agent", "utility"), ("utility", None)),
        ((), (None, None)),
    ],
)
def test_make_agent_runs_each_of_the_17_cases_as_the_eval_runner_does(
    mode: tuple[str, ...],
    built_as: tuple[str | None, str | None],
    mailbox: jsonl_mailbox.JsonlMailbox,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
):
    recorder = Recorder()
    built: list[tuple[str | None, str | None]] = []

    def build(
        config: settings.Settings,
        *,
        agent: str | None = None,
        arm: str | None = None,
        max_steps: int | None = None,
        time_limit_seconds: float | None = None,
        snapshot: str | None = None,
        memory_tokens: int | None = None,
    ) -> gathering_service.GatheringService:
        built.append((agent, arm))
        return gathering_service.GatheringService(
            mailbox,
            recorder,
            trace_files.FileTraceSink(tmp_path),
            max_steps=6,
            time_limit_seconds=120.0,
        )

    monkeypatch.setattr(settings, "load", lambda: CONFIG)
    monkeypatch.setattr(agent_cli, "build_service", build)
    cases: list[grading.Case] = agent_cli.load_cases(CONFIG)
    assert len(cases) == 17

    for case in cases:
        code = _main(monkeypatch, *mode, "--case", case.case_id)

        assert code == 0, case.case_id
        from_cli = recorder.asked[-1]
        assert from_cli.trigger == case.trigger_id
        assert from_cli.trigger_message is not None
        assert from_cli.trigger_message.id == case.trigger_id
        assert (from_cli.goal, from_cli.as_of) == (case.goal, case.as_of)
        # The eval runner asks for the very same run.
        row = asyncio.run(evaluation.run_case(build(CONFIG), case))
        assert row["crashed"] is False
        assert recorder.asked[-1] == from_cli

    assert len(recorder.asked) == 2 * 17
    assert set(built[::2]) == {built_as}
    assert "No case" not in capsys.readouterr().out


def test_an_unknown_case_is_refused_and_the_known_ones_are_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(settings, "load", lambda: CONFIG)

    code = _main(monkeypatch, "--arm", "A", "--case", "ZZ")

    assert code == 2
    told = capsys.readouterr().out
    assert "No case 'ZZ'" in told
    assert all(case_id in told for case_id in SEVENTEEN)


@pytest.mark.parametrize("agent", agent_cli.AGENT_KINDS)
@pytest.mark.parametrize("case_id", ["A2", "H1"])
def test_both_older_agents_still_run_a_case_outside_the_answer_key(
    agent: str,
    case_id: str,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: pathlib.Path,
    capsys: pytest.CaptureFixture[str],
):
    # The whole command with its real adapters and the fake model.
    config = settings.Settings(llm_model="test", runs_dir=str(tmp_path))
    monkeypatch.setattr(settings, "load", lambda: config)
    case = agent_cli.find_case(config, case_id)
    assert case is not None

    code = _main(monkeypatch, "--agent", agent, "--case", case_id)

    assert code == 0
    assert f"trigger      {case.trigger_id}" in capsys.readouterr().out
    (written,) = tmp_path.glob("*/trace.json")
    trace = traces.Trace.model_validate_json(written.read_text("utf-8"))
    assert trace.run.agent == agent
    assert (trace.trigger_id, trace.goal) == (case.trigger_id, case.goal)
    assert trace.run.as_of == case.as_of
    assert trace.pipeline is None


# --- A frozen snapshot is used only as its manifest names it ---------------

LABEL = "dev-500-v7"


def _manifest() -> dict[str, object]:
    path = agent_cli.in_repo(f"evals/snapshots/{LABEL}.json")
    return json.loads(path.read_text("utf-8"))


class Snapshots:
    """A store that holds one snapshot header and its mail ids."""

    def __init__(
        self, info: snapshots.Info | None, mail_ids: tuple[str, ...]
    ) -> None:
        self._info = info
        self._ids = mail_ids

    def find(self, snapshot_id: str) -> snapshots.Info | None:
        found = self._info
        return found if found and found.snapshot_id == snapshot_id else None

    def mail_ids(self, snapshot_id: str) -> tuple[str, ...]:
        return self._ids


def _info(**changes: object) -> snapshots.Info:
    manifest = _manifest()
    fields: dict[str, object] = {
        "snapshot_id": manifest["snapshot_id"],
        "digest": manifest["digest"],
        "label": LABEL,
        "mailbox": "germany-c",
        "compiler_version": manifest["compiler_version"],
        "mail_count": 500,
        "claim_count": 1277,
        "alias_count": 0,
    }
    return snapshots.Info.model_validate(fields | changes)


def test_a_snapshot_the_database_holds_as_frozen_is_used():
    ids = tuple(_manifest()["mail_ids"])  # type: ignore[arg-type]

    info, mail_ids = agent_cli.frozen_snapshot(
        Snapshots(_info(), ids),  # type: ignore[arg-type]
        LABEL,
    )

    assert info.snapshot_id == _manifest()["snapshot_id"]
    assert len(mail_ids) == 500


@pytest.mark.parametrize(
    ("store", "label", "said"),
    [
        (Snapshots(None, ()), "no-such-label", "No snapshot manifest"),
        (Snapshots(None, ()), LABEL, "is not in this database"),
        (
            Snapshots(_info(digest="0" * 64), ()),
            LABEL,
            "is not the one its manifest names",
        ),
        (
            Snapshots(_info(), ("m-00",)),
            LABEL,
            "is not the one its manifest names",
        ),
    ],
)
def test_a_snapshot_that_is_not_the_frozen_one_is_refused(
    store: Snapshots, label: str, said: str
):
    with pytest.raises(agent_cli.SnapshotError, match=said):
        agent_cli.frozen_snapshot(store, label)  # type: ignore[arg-type]


def test_an_arm_that_reads_memory_is_not_built_without_a_snapshot():
    with pytest.raises(agent_cli.SnapshotError, match="reads memory"):
        agent_cli.build_arm(CONFIG, arms.Arm.B)


def test_a_saved_run_finds_the_label_of_its_snapshot_again():
    manifest = _manifest()

    assert (
        agent_cli.snapshot_label(snapshot_id=str(manifest["snapshot_id"]))
        == LABEL
    )
    assert agent_cli.snapshot_label(snapshot_id="ms-none") is None
    # By mail alone: the three development snapshots hold the same mail,
    # which is all a search is held to.
    by_mail = agent_cli.snapshot_label(mail_ids=manifest["mail_ids"])  # type: ignore[arg-type]
    assert by_mail is not None
    other = json.loads(
        agent_cli.in_repo(f"evals/snapshots/{by_mail}.json").read_text("utf-8")
    )
    assert sorted(other["mail_ids"]) == sorted(manifest["mail_ids"])  # type: ignore[arg-type]
    assert agent_cli.snapshot_label(mail_ids=["m-00"]) is None


# --- Traces that travel with the repo -----------------------------------------


def test_a_trace_is_packed_and_found_again_where_its_file_is_gone(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(agent_cli, "_REPO", tmp_path)
    written = tmp_path / "runs" / "run-1" / "trace.json"
    written.parent.mkdir(parents=True)
    written.write_text('{"run_id": "run-1"}', "utf-8")

    packed = agent_cli.pack_trace(str(written))

    assert packed is not None
    assert packed == tmp_path / "evals" / "traces" / "run-1.json.gz"
    # The same trace packs to the same bytes: no time in the file.
    before = packed.read_bytes()
    again = agent_cli.pack_trace(str(written))
    assert again is not None
    assert again.read_bytes() == before

    # Another machine: the path the results file names does not exist.
    written.unlink()
    found = agent_cli.saved_trace("/somewhere/else/runs/run-1/trace.json")

    assert found == written
    assert found.read_text("utf-8") == '{"run_id": "run-1"}'


def test_a_trace_that_is_on_disk_is_read_where_it_is(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(agent_cli, "_REPO", tmp_path)
    elsewhere = tmp_path / "other" / "runs" / "run-2" / "trace.json"
    elsewhere.parent.mkdir(parents=True)
    elsewhere.write_text("{}", "utf-8")

    assert agent_cli.saved_trace(str(elsewhere)) == elsewhere


def test_a_trace_with_no_file_and_no_packed_copy_is_not_made_up(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    monkeypatch.setattr(agent_cli, "_REPO", tmp_path)

    assert not agent_cli.saved_trace("runs/run-3/trace.json").exists()
    assert agent_cli.pack_trace("runs/run-3/trace.json") is None
