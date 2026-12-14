import importlib.util
import json
import pathlib
import types

import pytest

from utility_driven_rag_agent import agent_cli
from utility_driven_rag_agent.gathering.application import case_review
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.infrastructure import jsonl_mailbox
from utility_driven_rag_agent.runtime import settings

_SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "review_cases.py"
CONFIG = settings.Settings(llm_model="test")


@pytest.fixture(scope="module")
def mailbox() -> jsonl_mailbox.JsonlMailbox:
    return jsonl_mailbox.JsonlMailbox(agent_cli.in_repo(CONFIG.mailbox_path))


@pytest.fixture(scope="module")
def seen() -> list[grading.Case]:
    return agent_cli.load_cases(CONFIG)


@pytest.fixture
def script(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
) -> types.ModuleType:
    """The script, with every file it writes moved to a temporary folder."""
    spec = importlib.util.spec_from_file_location("review_cases", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sealed = tmp_path / "held_out"
    monkeypatch.setattr(module, "_ROOT", tmp_path)
    monkeypatch.setattr(module, "SHEET", tmp_path / "review" / "dev.md")
    monkeypatch.setattr(module, "EARLIER_SHEET", tmp_path / "earlier.md")
    monkeypatch.setattr(module, "SEALED", sealed)
    monkeypatch.setattr(module, "CANDIDATES", sealed / "candidates.jsonl")
    monkeypatch.setattr(module, "VARIANTS", sealed / "variants.json")
    monkeypatch.setattr(module, "NEW_SHEET", sealed / "review.md")
    monkeypatch.setattr(module, "PROBLEMS", sealed / "problems.txt")
    monkeypatch.setattr(module, "HELD_OUT", sealed / "cases.jsonl")
    monkeypatch.setattr(module, "JOINED", tmp_path / "extra.jsonl")
    monkeypatch.setattr(module, "RECORD", tmp_path / "splits.json")
    sealed.mkdir()
    return module


def _quote(message: mail.Message) -> str:
    return " ".join(message.body.split()[:4])


def _fresh_pair(
    mailbox: jsonl_mailbox.JsonlMailbox, seen: list[grading.Case]
) -> tuple[mail.Message, mail.Message]:
    """A trigger and an earlier mail in threads no seen case touches."""
    touched = {
        thread
        for member in case_review.members(seen, mailbox, seen=True)
        for thread in member.thread_ids
    }
    free = [
        message
        for message in mailbox.all_messages()
        if message.thread_id not in touched and len(message.body.split()) > 6
    ]
    free.sort(key=lambda message: (message.sent_at, message.id))
    earlier, trigger = free[10], free[-10]
    assert earlier.sent_at < trigger.sent_at
    assert earlier.thread_id != trigger.thread_id
    return trigger, earlier


def _new_case(
    case_id: str, trigger: mail.Message, earlier: mail.Message
) -> grading.Case:
    return grading.Case(
        case_id=case_id,
        behaviour="A",
        trigger_id=trigger.id,
        as_of=trigger.sent_at,
        goal="What must be known first?",
        critical_ids=[earlier.id],
        critical_groups=[[earlier.id]],
        superseded_ids=[],
        noise_ids=[],
        expect_gap=False,
        expect_conflict=False,
        expect_no_gathering=False,
        quotes={trigger.id: _quote(trigger), earlier.id: _quote(earlier)},
        verified_by="test",
        notes="Made up by a test.",
    )


def _candidates(
    mailbox: jsonl_mailbox.JsonlMailbox, seen: list[grading.Case]
) -> list[grading.Case]:
    trigger, earlier = _fresh_pair(mailbox, seen)
    return [
        # Touches nothing seen.
        _new_case("FRESH", trigger, earlier),
        # A seen case under a new id: the same trigger and needed mail.
        seen[0].model_copy(update={"case_id": "RELATED"}),
        # Touches nothing seen, and the reviewer will not accept it.
        _new_case("UNMARKED", trigger, earlier),
    ]


def _write(script: types.ModuleType, cases: list[grading.Case]) -> None:
    script.CANDIDATES.write_text(
        "".join(case.model_dump_json() + "\n" for case in cases), "utf-8"
    )


def _accept(script: types.ModuleType, *case_ids: str) -> None:
    sheet = script.NEW_SHEET.read_text("utf-8")
    for case_id in case_ids:
        before = f"## {case_id}\n\n- [ ] accept"
        assert before in sheet
        sheet = sheet.replace(before, f"## {case_id}\n\n- [x] accept")
    script.NEW_SHEET.write_text(sheet, "utf-8")


def _sealed_words(cases: list[grading.Case]) -> list[str]:
    """Everything of the new cases that must never be printed."""
    return [
        word
        for case in cases
        for word in (case.case_id, case.trigger_id, *case.quotes.values())
    ]


def test_the_development_sheet_holds_the_17_cases_and_keeps_ticks(
    script: types.ModuleType,
    seen: list[grading.Case],
    capsys: pytest.CaptureFixture[str],
):
    assert script.sheet(CONFIG) == 0
    first = script.SHEET.read_text("utf-8")
    assert all(f"## {case.case_id}\n" in first for case in seen)
    assert "NOT IN THE MAILBOX" not in first
    assert "'open': 17" in capsys.readouterr().out

    script.SHEET.write_text(
        first.replace("## A1\n\n- [ ] accept", "## A1\n\n- [x] accept").replace(
            "## H5\n\n- [ ] accept\n- [ ] reject, because:",
            "## H5\n\n- [ ] accept\n- [x] reject, because: not needed",
        ),
        "utf-8",
    )
    assert script.sheet(CONFIG) == 0

    again = script.SHEET.read_text("utf-8")
    assert "## A1\n\n- [x] accept" in again
    assert "- [x] reject, because: not needed" in again
    out = capsys.readouterr().out
    assert "'accepted': 1" in out
    assert "'rejected': 1" in out
    assert "'open': 15" in out


def test_the_17_development_cases_are_well_formed(
    mailbox: jsonl_mailbox.JsonlMailbox, seen: list[grading.Case]
):
    assert len(seen) == 17
    for case in seen:
        assert case_review.case_problems(case, mailbox) == [], case.case_id


def test_new_cases_are_split_and_nothing_of_them_is_printed(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
    capsys: pytest.CaptureFixture[str],
):
    new = _candidates(mailbox, seen)
    _write(script, new)

    assert script.new_sheet(CONFIG) == 0
    _accept(script, "FRESH", "RELATED")
    assert script.split(CONFIG) == 0
    assert script.status(CONFIG) == 0

    held = script.HELD_OUT.read_text("utf-8").splitlines()
    joined = script.JOINED.read_text("utf-8").splitlines()
    assert [json.loads(line)["case_id"] for line in held] == ["FRESH"]
    assert [json.loads(line)["case_id"] for line in joined] == ["RELATED"]

    record = json.loads(script.RECORD.read_text("utf-8"))
    assert record["development"]["cases"] == 18
    assert record["development"]["seen"] == 17
    assert record["development"]["joined_from_new"] == 1
    assert record["held_out"]["cases"] == 1
    assert record["held_out"]["groups"] == 1
    assert record["held_out"]["kinds"]["needs earlier mail"] == 1
    assert record["new_cases"]["not_accepted"] == 1
    assert record["new_cases"]["review"]["accepted"] == 2
    # The record and the screen hold counts and fingerprints only.
    printed = capsys.readouterr().out
    recorded = script.RECORD.read_text("utf-8")
    fresh = [case for case in new if case.case_id != "RELATED"]
    for word in _sealed_words(fresh):
        assert word not in printed, word
        assert word not in recorded, word
    assert "RELATED" not in printed


def test_a_changed_held_out_file_is_noticed(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
):
    _write(script, _candidates(mailbox, seen))
    script.new_sheet(CONFIG)
    _accept(script, "FRESH")
    script.split(CONFIG)

    script.HELD_OUT.write_text("", "utf-8")

    assert script.status(CONFIG) == 1


def test_a_case_that_breaks_a_rule_is_left_out_and_only_counted(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
    capsys: pytest.CaptureFixture[str],
):
    trigger, earlier = _fresh_pair(mailbox, seen)
    late = _new_case("LATE", earlier, trigger)
    script.CANDIDATES.write_text(
        late.model_dump_json() + '\n{"case_id": "BROKEN", "secret": 1}\n',
        "utf-8",
    )

    assert script.new_sheet(CONFIG) == 0

    printed = capsys.readouterr().out
    assert "0 well formed, 2 problems" in printed
    for word in ("LATE", "BROKEN", "secret", trigger.id, earlier.id):
        assert word not in printed
    listed = script.PROBLEMS.read_text("utf-8")
    assert "was not sent before the trigger" in listed
    assert "line 2: does not parse" in listed
    assert "## LATE" not in script.NEW_SHEET.read_text("utf-8")


def test_a_failure_in_a_sealed_command_prints_its_kind_only(
    script: types.ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    def fails(config: settings.Settings) -> int:
        raise ValueError("related cases are in both splits: SEALED-ID")

    monkeypatch.setitem(script._COMMANDS, "split", fails)
    monkeypatch.setattr("sys.argv", ["review_cases", "split"])

    with pytest.raises(SystemExit) as stopped:
        script.main()

    assert stopped.value.code == 2
    printed = capsys.readouterr().out
    assert "FAILED with ValueError" in printed
    assert "SEALED-ID" not in printed
    assert "SEALED-ID" in (script.SEALED / "error.txt").read_text("utf-8")


def test_no_development_case_file_is_in_the_sealed_folder():
    for case_set in agent_cli.CASE_SETS:
        for path in agent_cli.case_files_of(CONFIG, case_set):
            assert "held_out" not in path.parts, path


# --- Several writers, a snapshot, second readers, no person's tick ------------


def _ids(path: pathlib.Path) -> list[str]:
    lines = path.read_text("utf-8").splitlines()
    return [json.loads(line)["case_id"] for line in lines]


def _reject(script: types.ModuleType, case_id: str) -> None:
    sheet = script.NEW_SHEET.read_text("utf-8")
    start = sheet.index(f"## {case_id}\n")
    box = sheet.index("- [ ] reject", start)
    script.NEW_SHEET.write_text(
        sheet[:box] + "- [x] reject" + sheet[box + len("- [ ] reject") :],
        "utf-8",
    )


def test_every_candidates_file_is_read(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
):
    trigger, earlier = _fresh_pair(mailbox, seen)
    _write(script, [_new_case("FIRST", trigger, earlier)])
    (script.SEALED / "candidates-2.jsonl").write_text(
        _new_case("SECOND", trigger, earlier).model_dump_json()
        + '\n{"case_id": "BROKEN"}\n',
        "utf-8",
    )

    assert script.new_sheet(CONFIG) == 0

    sheet = script.NEW_SHEET.read_text("utf-8")
    assert "## FIRST" in sheet
    assert "## SECOND" in sheet
    listed = script.PROBLEMS.read_text("utf-8")
    assert "candidates-2.jsonl line 2: does not parse" in listed


def test_a_case_that_names_mail_outside_the_snapshot_is_left_out(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    trigger, earlier = _fresh_pair(mailbox, seen)
    folder = script._ROOT / "evals" / "snapshots"
    folder.mkdir(parents=True)
    (folder / "small.json").write_text(
        json.dumps({"mail_ids": [trigger.id]}), "utf-8"
    )
    monkeypatch.setattr(script, "_options", script.Options(snapshot="small"))
    _write(script, [_new_case("OUTSIDE", trigger, earlier)])

    assert script.new_sheet(CONFIG) == 0

    assert "0 well formed, 1 problems" in capsys.readouterr().out
    listed = script.PROBLEMS.read_text("utf-8")
    assert f"{earlier.id} is not mail of snapshot small" in listed


def test_without_the_option_an_unticked_case_is_in_no_split(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
):
    _write(script, _candidates(mailbox, seen))
    script.new_sheet(CONFIG)

    assert script.split(CONFIG) == 0

    assert _ids(script.HELD_OUT) == []
    assert _ids(script.JOINED) == []


def test_asked_to_unticked_cases_are_split_and_a_rejected_one_never(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    _write(script, _candidates(mailbox, seen))
    script.new_sheet(CONFIG)
    _reject(script, "UNMARKED")
    monkeypatch.setattr(script, "_options", script.Options(unreviewed=True))

    assert script.split(CONFIG) == 0

    assert _ids(script.HELD_OUT) == ["FRESH"]
    assert _ids(script.JOINED) == ["RELATED"]
    record = json.loads(script.RECORD.read_text("utf-8"))
    new = record["new_cases"]
    # The record does not pass them off as reviewed.
    assert new["review"]["accepted"] == 0
    assert new["taken_without_a_persons_review"] == 2
    assert new["not_accepted"] == 1
    assert "2 of the new cases in a split were not reviewed by a person" in (
        capsys.readouterr().out
    )


def test_a_case_no_second_reader_kept_is_left_out(
    script: types.ModuleType,
    mailbox: jsonl_mailbox.JsonlMailbox,
    seen: list[grading.Case],
    monkeypatch: pytest.MonkeyPatch,
):
    _write(script, _candidates(mailbox, seen))
    script.new_sheet(CONFIG)
    # FRESH is kept by one and dropped by none. UNMARKED is kept by one
    # and dropped by another. RELATED was read by nobody.
    (script.SEALED / "crosscheck-1.json").write_text(
        json.dumps({"FRESH": "keep", "UNMARKED": "keep"}), "utf-8"
    )
    (script.SEALED / "crosscheck-2.json").write_text(
        json.dumps({"UNMARKED": "drop"}), "utf-8"
    )
    monkeypatch.setattr(script, "_options", script.Options(unreviewed=True))

    assert script.split(CONFIG) == 0

    assert _ids(script.HELD_OUT) == ["FRESH"]
    assert _ids(script.JOINED) == []
    reader = json.loads(script.RECORD.read_text("utf-8"))["new_cases"][
        "second_reader"
    ]
    assert reader == {"voted": True, "kept": 1, "not_kept": 2}
