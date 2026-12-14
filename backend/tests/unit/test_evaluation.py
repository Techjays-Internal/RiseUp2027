"""The eval runner's rows, over the real service and arm A with fakes.

Regression tests for two CP1 findings: mail packed for a writer that was
never called earned credit, and a run without a search ended the whole
case set.
"""

from collections.abc import Sequence
import pathlib

import pytest

from utility_driven_rag_agent.gathering.application import evaluation
from utility_driven_rag_agent.gathering.application import gathering_service
from utility_driven_rag_agent.gathering.application import pipeline
from utility_driven_rag_agent.gathering.domain import arms
from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import briefs
from utility_driven_rag_agent.gathering.domain import budgets
from utility_driven_rag_agent.gathering.domain import grading
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import retrieval
from utility_driven_rag_agent.gathering.domain import traces
from utility_driven_rag_agent.gathering.infrastructure import pipeline_adapters
from utility_driven_rag_agent.gathering.infrastructure import trace_files

OWNER = "chris.germany@enron.com"
QUOTE = "The volume agreed is 35,465 Dth/d."


def _mail(number: int, body: str, quoted: str = "") -> mail.Message:
    return mail.Message(
        id=f"m-{number:02d}",
        thread_id=f"t-{number}",
        sent_at=f"2002-01-{number:02d}T10:00:00Z",
        sender="a@example.com",
        to=(OWNER,),
        cc=(),
        subject=f"subject {number}",
        body=body,
        quoted=quoted,
    )


def _trigger(number: int) -> mail.Message:
    return mail.Message(
        id=f"m-{number}",
        thread_id=f"t-{number}",
        sent_at="2002-02-01T09:00:00Z",
        sender="pipeline@example.com",
        to=(OWNER,),
        cc=(),
        subject="Capacity release",
        body="We release 35,679 Dth/d back on July 1.",
        quoted="",
    )


OLD = _mail(1, QUOTE)
REPLY = _mail(2, "Use the Boston Gas contract.", quoted=f"> {QUOTE}")
OTHER = _mail(3, "Posting is due by June 28.")
MAILS = (OLD, REPLY, OTHER)
TRIGGERS = {n: _trigger(n) for n in (90, 91, 92, 93)}


def _case(number: int, **changes: object) -> grading.Case:
    fields: dict[str, object] = {
        "case_id": f"T{number}",
        "behaviour": "A",
        "trigger_id": f"m-{number}",
        "as_of": TRIGGERS[number].sent_at,
        "goal": "What must be known first?",
        "critical_ids": ["m-01"],
        "critical_groups": [["m-01"]],
        "superseded_ids": [],
        "noise_ids": [],
        "expect_gap": False,
        "expect_conflict": False,
        "expect_no_gathering": False,
        "quotes": {"m-01": QUOTE},
        "verified_by": "test",
        "notes": "",
    }
    return grading.Case.model_validate(fields | changes)


class Search:
    def __init__(self, *, fails: bool = False) -> None:
        self._fails = fails
        self.calls = 0

    def _hits(self, ids: Sequence[str]) -> list[retrieval.Hit]:
        return [
            retrieval.Hit(message_id=one, rank=rank, score=1 / rank)
            for rank, one in enumerate(ids, start=1)
        ]

    def by_text(
        self, query: str, eligible: retrieval.Eligibility, limit: int
    ) -> list[retrieval.Hit]:
        self.calls += 1
        if self._fails:
            raise pipeline.SearchError("the database is gone")
        return self._hits(["m-01", "m-03"])

    def by_vector(
        self,
        vector: Sequence[float],
        eligible: retrieval.Eligibility,
        limit: int,
    ) -> list[retrieval.Hit]:
        return self._hits(["m-01", "m-02"])

    def fetch(
        self, message_ids: Sequence[str], eligible: retrieval.Eligibility
    ) -> list[mail.Message]:
        by_id = {one.id: one for one in MAILS}
        return [by_id[one] for one in message_ids if one in by_id]


class Embedder:
    async def embed_query(self, text: str) -> list[float]:
        return [0.0] * pipeline.VECTOR_DIMENSIONS


class Writer:
    """Composes with the real wording. Cites m-01 when it is called."""

    def __init__(self) -> None:
        self._real = pipeline_adapters.PydanticAIEvidenceWriter(
            None, owner=OWNER
        )
        self.calls = 0

    def compose(
        self,
        request: gathering_service.RunRequest,
        blocks: Sequence[str],
        memory: str = "",
    ) -> tuple[str, str]:
        return self._real.compose(request, blocks, memory)

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> pipeline.Written:
        self.calls += 1
        return pipeline.Written(
            brief=briefs.Brief(
                situation="A release is asked for.",
                evidence=[
                    briefs.EvidenceItem(
                        claim="The agreed volume was 35,465 Dth/d.",
                        why_it_matters="It is the earlier figure.",
                        label=briefs.Label.STATED,
                        status=briefs.Status.ACTIVE,
                        message_ids=["m-01"],
                    )
                ],
                conflicts=[],
                gaps=[],
                uncertain=[],
            ),
            step=traces.TraceStep(
                kind=traces.StepKind.MODEL,
                name=pipeline.WRITER,
                latency_seconds=2.0,
                input_tokens=900,
                output_tokens=100,
            ),
        )


class Clock:
    def __init__(self, step: float) -> None:
        self._now = 0.0
        self._step = step

    def now(self) -> float:
        self._now += self._step
        return self._now


class Store:
    def find(self, message_id: str) -> mail.Message | None:
        every = {one.id: one for one in (*MAILS, *TRIGGERS.values())}
        return every.get(message_id)


class Built:
    """One service over arm A, with the fakes it was built from."""

    def __init__(
        self,
        folder: pathlib.Path,
        *,
        search_fails: bool = False,
        clock_step: float = 0.5,
        ceilings: budgets.Ceilings | None = None,
        contexts: budgets.ContextLimits | None = None,
    ) -> None:
        self.search = Search(fails=search_fails)
        self.writer = Writer()
        self.service = gathering_service.GatheringService(
            Store(),
            pipeline.PipelineAgent(
                arm=arms.Arm.A,
                search=self.search,
                embedder=Embedder(),
                writer=self.writer,
                clock=Clock(clock_step),
                mailbox="germany-c",
                access_scopes=("owner",),
                model_name="fake-model",
                embedding_model="fake-embedder",
                write_output_tokens=1500,
                ceilings=ceilings,
                contexts=contexts,
            ),
            trace_files.FileTraceSink(folder),
            max_steps=6,
            time_limit_seconds=120.0,
        )


class ByTrigger:
    """Sends each trigger to its own service, and counts the runs."""

    def __init__(self, services: dict[str, evaluation.Runner]) -> None:
        self._services = services
        self.ran: list[str] = []

    async def run(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> gathering_service.GatheringResult:
        self.ran.append(trigger)
        return await self._services[trigger].run(
            trigger, goal=goal, as_of=as_of
        )


class Broken:
    async def run(
        self,
        trigger: str,
        *,
        goal: str | None = None,
        as_of: str | None = None,
    ) -> gathering_service.GatheringResult:
        raise RuntimeError("the model server is down")


# --- No credit for mail that reached no writer ----------------------------


async def test_a_run_that_calls_the_writer_is_credited_what_it_showed(
    tmp_path: pathlib.Path,
):
    built = Built(tmp_path)

    row = await evaluation.run_case(built.service, _case(90))

    assert (row["crashed"], row["passed"]) == (False, True)
    assert row["stop_reason"] == "finished"
    assert row["writer_called"] is True
    assert row["shown_ids"] == ["m-01", "m-02", "m-03"]
    # Merged order: m-01 is on both paths, the other two tie, by id.
    assert row["packed_ids"] == ["m-01", "m-02", "m-03"]
    assert row["critical_groups"] == 1
    assert row["critical_groups_found"] == 1
    assert row["critical_groups_shown"] == 1
    assert row["critical_groups_quote_shown"] == 1
    assert row["evidence_tokens_delivered"] == row["evidence_tokens"] > 0
    assert row["writer_input_sha256"] == row["proposed_input_sha256"]
    assert row["refused"] is None


@pytest.mark.parametrize(
    ("limits", "resource"),
    [
        ({"contexts": budgets.ContextLimits(default=1600)}, "context"),
        ({"clock_step": 30.0}, "elapsed_seconds"),
    ],
)
async def test_a_writer_that_was_refused_earns_no_delivery_credit(
    tmp_path: pathlib.Path, limits: dict[str, object], resource: str
):
    built = Built(tmp_path, **limits)  # pyright: ignore[reportArgumentType]

    row = await evaluation.run_case(built.service, _case(90))

    assert built.writer.calls == 0
    assert (row["crashed"], row["passed"]) == (False, False)
    assert row["stop_reason"] == "budget"
    assert row["refused"].startswith(f"{resource}: ")
    assert (row["model_calls"], row["writer_called"]) == (0, False)
    # The search did find the needed mail, and the packer did choose it.
    assert row["searches_tried"] == 1
    assert row["critical_groups_found"] == 1
    # Merged order: m-01 is on both paths, the other two tie, by id.
    assert row["packed_ids"] == ["m-01", "m-02", "m-03"]
    assert row["proposed_input_sha256"] is not None
    # None of it reached a writer, so none of it is credited.
    assert row["shown_ids"] == []
    assert row["critical_groups_shown"] == 0
    assert row["critical_groups_quote_shown"] == 0
    assert row["evidence_tokens_delivered"] == 0
    assert row["writer_input_sha256"] is None
    assert row["cited_ids"] == []
    assert "the writer was not called" in evaluation.line(row)


async def test_the_saved_trace_of_a_refused_writer_gives_no_credit_either(
    tmp_path: pathlib.Path,
):
    built = Built(tmp_path, contexts=budgets.ContextLimits(default=1600))
    case = _case(90)
    row = await evaluation.run_case(built.service, case)

    saved = traces.Trace.model_validate_json(
        pathlib.Path(row["trace_path"]).read_text("utf-8")
    )

    assert saved.pipeline is not None
    assert saved.run.returned_ids == []
    again = evaluation.delivery(case, saved.pipeline)
    assert again["critical_groups_shown"] == 0
    assert again["critical_groups_quote_shown"] == 0


# --- A stopped run passes no case -----------------------------------------
#
# CP1 revalidation: a run that a ceiling stopped has a brief written by
# code, with one gap that holds the reason and no evidence. That brief
# passed every case expecting a gap, and with no search also every case
# that needs no lookup.

NO_LOOKUP = {
    "behaviour": "B",
    "critical_ids": [],
    "critical_groups": [],
    "quotes": {},
    "expect_no_gathering": True,
}
A_GAP = {
    "behaviour": "D",
    "critical_ids": [],
    "critical_groups": [],
    "quotes": {},
    "expect_gap": True,
}
NO_SEARCH = {"ceilings": budgets.Ceilings(retrieval_requests=0)}
SMALL_CONTEXT = {"contexts": budgets.ContextLimits(default=1600)}


class SilentWriter(Writer):
    """Writes a brief with no evidence and one gap of its own."""

    async def write(
        self, system: str, prompt: str, *, seconds: float, attempts: int = 1
    ) -> pipeline.Written:
        written = await super().write(system, prompt, seconds=seconds)
        return pipeline.Written(
            brief=briefs.Brief(
                situation="Nothing earlier is needed.",
                evidence=[],
                conflicts=[],
                gaps=["The earlier volume was not found."],
                uncertain=[],
            ),
            step=written.step,
        )


def _check(row: dict[str, object], name: str) -> dict[str, object]:
    checks: list[dict[str, object]] = row["checks"]  # pyright: ignore[reportAssignmentType]
    return next(check for check in checks if check["name"] == name)


@pytest.mark.parametrize(
    ("limits", "expects", "legacy"),
    [
        # No search and no evidence: all a no-lookup case checks.
        (NO_SEARCH, NO_LOOKUP, True),
        # One search was made, so the no-lookup check fails by itself.
        (SMALL_CONTEXT, NO_LOOKUP, False),
        # The gap that code wrote satisfies the gap check, both ways.
        (NO_SEARCH, A_GAP, True),
        (SMALL_CONTEXT, A_GAP, True),
    ],
)
async def test_a_stopped_run_fails_its_case_whatever_its_brief_satisfies(
    tmp_path: pathlib.Path,
    limits: dict[str, object],
    expects: dict[str, object],
    legacy: bool,
):
    stopped = Built(tmp_path, **limits)  # pyright: ignore[reportArgumentType]
    sound = Built(tmp_path)
    runner = ByTrigger({"m-90": stopped.service, "m-91": sound.service})

    rows = await evaluation.run_cases(runner, [_case(90, **expects), _case(91)])

    row, following = rows
    # The row is kept, with its stop reason and nothing delivered.
    assert (row["case_id"], row["crashed"]) == ("T90", False)
    assert row["stop_reason"] == "budget"
    assert (row["writer_called"], row["model_calls"]) == (False, 0)
    assert stopped.writer.calls == 0
    assert (row["shown_ids"], row["cited_ids"]) == ([], [])
    assert row["evidence_tokens_delivered"] == 0
    assert row["writer_input_sha256"] is None
    # What the brief's own checks say is kept, and is not the grade.
    assert row["brief_checks_passed"] is legacy
    assert row["passed"] is False
    written = _check(row, evaluation.BRIEF_WRITTEN)
    assert written["passed"] is False
    assert "the writer was never called" in str(written["detail"])
    assert "brief_written: " in evaluation.line(row)
    # The case after it runs as usual.
    assert runner.ran == ["m-90", "m-91"]
    assert (following["case_id"], following["passed"]) == ("T91", True)
    assert _check(following, evaluation.BRIEF_WRITTEN)["passed"] is True


async def test_a_run_stopped_by_an_error_fails_a_gap_case_too(
    tmp_path: pathlib.Path,
):
    built = Built(tmp_path, search_fails=True)

    row = await evaluation.run_case(built.service, _case(90, **A_GAP))

    assert row["stop_reason"] == "error"
    # The older `bounded` check fails an error stop already. The new
    # check says the same in the arm's own terms.
    assert _check(row, "bounded")["passed"] is False
    assert row["brief_checks_passed"] is False
    assert row["passed"] is False
    assert "the run stopped (error)" in str(
        _check(row, evaluation.BRIEF_WRITTEN)["detail"]
    )


async def test_a_gap_the_writer_named_passes_a_gap_case(
    tmp_path: pathlib.Path,
):
    built = Built(tmp_path)
    built.writer.__class__ = SilentWriter

    row = await evaluation.run_case(built.service, _case(90, **A_GAP))

    assert built.writer.calls == 1
    assert (row["stop_reason"], row["writer_called"]) == ("finished", True)
    assert (row["brief_checks_passed"], row["passed"]) == (True, True)


async def test_choosing_no_lookup_stays_gradable_when_the_writer_wrote(
    tmp_path: pathlib.Path,
):
    # Arm A always searches once. A later arm may decide to search
    # nothing and still call its writer. Such a run is made here from a
    # finished one: no search in its record, no tool call in its facts.
    built = Built(tmp_path)
    built.writer.__class__ = SilentWriter
    case = _case(90, **NO_LOOKUP)
    finished = await built.service.run(
        case.trigger_id, goal=case.goal, as_of=case.as_of
    )
    record = finished.trace.pipeline
    assert record is not None
    assert record.writer_input is not None
    chose_none = finished.trace.model_copy(
        update={
            "run": finished.trace.run.model_copy(update={"tool_calls": 0}),
            "pipeline": record.model_copy(update={"searches": ()}),
        }
    )

    searched = evaluation.graded(case, finished.trace)
    looked_nothing_up = evaluation.graded(case, chose_none)

    # With its one search arm A fails a no-lookup case, as before.
    assert searched["passed"] is False
    assert _check(searched, evaluation.BRIEF_WRITTEN)["passed"] is True
    # Without one, and with a brief the writer wrote, the case passes.
    assert looked_nothing_up["searches_tried"] == 0
    assert looked_nothing_up["writer_called"] is True
    assert looked_nothing_up["passed"] is True


# --- A run without a search is a row, not the end of the set --------------


async def test_a_failed_and_a_refused_search_give_rows_and_the_set_goes_on(
    tmp_path: pathlib.Path,
):
    failing = Built(tmp_path, search_fails=True)
    none_allowed = Built(
        tmp_path, ceilings=budgets.Ceilings(retrieval_requests=0)
    )
    sound = Built(tmp_path)
    runner = ByTrigger(
        {
            "m-90": failing.service,
            "m-91": none_allowed.service,
            "m-92": sound.service,
        }
    )
    told: list[str] = []

    rows = await evaluation.run_cases(
        runner,
        [_case(90), _case(91), _case(92)],
        tell=lambda row: told.append(evaluation.line(row)),
    )

    assert runner.ran == ["m-90", "m-91", "m-92"]
    assert [row["case_id"] for row in rows] == ["T90", "T91", "T92"]
    assert [row["crashed"] for row in rows] == [False, False, False]
    assert [row["passed"] for row in rows] == [False, False, True]
    assert len(told) == 3

    failed, refused, fine = rows
    # The stop reason is kept, and the attempted search is counted.
    assert failed["stop_reason"] == "error"
    assert "the database is gone" in failed["stop_detail"]
    assert (failed["searches_tried"], failed["searches_failed"]) == (1, 1)
    assert failed["tool_calls"] == 1
    assert failing.search.calls == 1
    # No search was allowed: none was tried, and the row says why.
    assert refused["stop_reason"] == "budget"
    assert refused["refused"].startswith("retrieval_requests: ")
    assert (refused["searches_tried"], refused["searches_failed"]) == (0, 0)
    assert refused["tool_calls"] == 0
    assert none_allowed.search.calls == 0
    for row in (failed, refused):
        assert row["critical_groups"] == 1
        assert row["critical_groups_found"] == 0
        assert row["critical_groups_shown"] == 0
        assert row["critical_groups_quote_shown"] == 0
        assert (row["packed_ids"], row["shown_ids"]) == ([], [])
        assert row["writer_called"] is False
        assert row["model_calls"] == 0
    assert fine["critical_groups_shown"] == 1


async def test_a_run_that_raises_gives_a_crashed_row_and_the_set_goes_on(
    tmp_path: pathlib.Path,
):
    runner = ByTrigger({"m-90": Broken(), "m-91": Built(tmp_path).service})

    rows = await evaluation.run_cases(runner, [_case(90), _case(91)])

    assert [row["crashed"] for row in rows] == [True, False]
    assert rows[0]["error"] == "RuntimeError: the model server is down"
    assert (rows[0]["passed"], rows[0]["checks"]) == (False, [])
    assert rows[1]["passed"] is True
    assert "the run crashed" in evaluation.line(rows[0])


async def test_a_run_that_cannot_be_read_gives_a_crashed_row(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    def unreadable(case: grading.Case, trace: traces.Trace) -> grading.Grade:
        if case.case_id == "T90":
            raise IndexError("list index out of range")
        return grading.Grade(case_id=case.case_id, passed=True, checks=[])

    monkeypatch.setattr(grading, "grade", unreadable)
    built = Built(tmp_path)

    rows = await evaluation.run_cases(built.service, [_case(90), _case(91)])

    assert [row["crashed"] for row in rows] == [True, False]
    assert rows[0]["error"] == (
        "reading the run: IndexError: list index out of range"
    )
    # The run was made and its trace is kept, to see what went wrong.
    assert pathlib.Path(rows[0]["trace_path"]).is_file()


async def test_an_older_agent_has_no_delivery_part(tmp_path: pathlib.Path):
    class Legacy:
        async def gather(
            self, request: gathering_service.RunRequest
        ) -> gathering_service.RunOutcome:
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

    service = gathering_service.GatheringService(
        Store(),
        Legacy(),
        trace_files.FileTraceSink(tmp_path),
        max_steps=6,
        time_limit_seconds=120.0,
    )

    row = await evaluation.run_case(service, _case(90))

    assert row["crashed"] is False
    assert "arm" not in row
    assert "critical_groups_shown" not in row
    assert evaluation.line(row).startswith("FAIL  T90")


async def test_an_older_agent_keeps_the_grade_of_its_brief_checks(
    tmp_path: pathlib.Path,
):
    # The two older agents have no writer step. Their grade is what it
    # always was: the checks of `grading.grade`, and nothing else.
    class StoppedLegacy:
        async def gather(
            self, request: gathering_service.RunRequest
        ) -> gathering_service.RunOutcome:
            return gathering_service.RunOutcome(
                brief=briefs.Brief(
                    situation="Stopped.",
                    evidence=[],
                    conflicts=[],
                    gaps=["The budget was spent."],
                    uncertain=[],
                ),
                stop_reason=briefs.StopReason.BUDGET,
                stop_detail="the item budget was spent",
                model="fake-model",
                steps=[],
                returned_ids=[],
                seconds=0.1,
            )

    service = gathering_service.GatheringService(
        Store(),
        StoppedLegacy(),
        trace_files.FileTraceSink(tmp_path),
        max_steps=6,
        time_limit_seconds=120.0,
    )
    case = _case(90, **A_GAP)

    row = await evaluation.run_case(service, case)

    assert "brief_checks_passed" not in row
    assert evaluation.BRIEF_WRITTEN not in [c["name"] for c in row["checks"]]
    saved = traces.Trace.model_validate_json(
        pathlib.Path(row["trace_path"]).read_text("utf-8")
    )
    assert row["passed"] is grading.grade(case, saved).passed
    assert row["passed"] is True


# --- After the CP3 review: a failed run keeps what its case needs -----------


async def test_a_failed_run_keeps_its_needs_in_the_totals(
    tmp_path: pathlib.Path,
):
    runner = ByTrigger({"m-90": Broken(), "m-91": Built(tmp_path).service})
    cases = [
        _case(90, superseded_ids=["m-02"], expect_gap=True),
        _case(91),
    ]

    rows = await evaluation.run_cases(runner, cases)

    failed, fine = rows
    assert (failed["crashed"], failed["failure"]) == (True, "run_failed")
    assert failed["critical_groups"] == 1
    assert failed["critical_groups_delivered"] == 0
    # Every grade the case asks for fails. Sources has no brief to grade.
    assert failed["aspects"] == {
        "context": False,
        "sources": None,
        "conflicts": False,
        "gaps": False,
        "stop": False,
        "trajectory": False,
    }
    assert failed["lost_at"] == ["control"]
    before = aspects.tally(evaluation.aspect_reports([fine]))["needs"]
    after = aspects.tally(evaluation.aspect_reports(rows))["needs"]
    # One need of the run that ran. Two more of the one that failed:
    # the needed mail and the replaced one.
    assert (before["needs"], after["needs"]) == (1, 3)
    assert after["reached_the_writer"] == before["reached_the_writer"] == 1
    assert (after["in_failed_runs"], after["lost_at_control"]) == (2, 2)
    assert after["cannot_tell"] == before["cannot_tell"]
    grades = aspects.tally(evaluation.aspect_reports(rows))["aspects"]
    assert (grades["context_graded"], grades["context_passed"]) == (2, 1)
    assert (grades["stop_graded"], grades["stop_passed"]) == (2, 1)
    assert grades["sources_graded"] == 1
    text = "\n".join(evaluation.aspect_lines(rows))
    assert "What the cases need: 3 things." in text
    assert "in runs that failed: 2" in text


async def test_an_unreadable_record_is_told_from_a_failed_run(
    tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch
):
    def unreadable(case: grading.Case, trace: traces.Trace) -> grading.Grade:
        raise IndexError("list index out of range")

    monkeypatch.setattr(grading, "grade", unreadable)

    row = await evaluation.run_case(Built(tmp_path).service, _case(90))

    assert (row["crashed"], row["failure"]) == (True, "record_unreadable")
    assert "the run's record could not be read" in evaluation.line(row)
    needs = aspects.tally(evaluation.aspect_reports([row]))["needs"]
    # The need is kept and nothing is credited. No stage can be named.
    assert (needs["needs"], needs["reached_the_writer"]) == (1, 0)
    assert (needs["in_unreadable_records"], needs["in_failed_runs"]) == (1, 0)
    assert (needs["cannot_tell"], needs["lost_at_control"]) == (1, 0)
    assert row["aspects"]["context"] is False


async def test_a_failed_row_saved_without_its_report_needs_its_case(
    tmp_path: pathlib.Path,
):
    fine = await evaluation.run_case(Built(tmp_path).service, _case(91))
    # A row as an earlier results file holds it.
    old = {"case_id": "T90", "crashed": True, "passed": False, "checks": []}

    with pytest.raises(ValueError, match="Give its case"):
        evaluation.aspect_reports([fine, old])

    reports = evaluation.aspect_reports([fine, old], {"T90": _case(90)})
    assert aspects.tally(reports)["needs"]["needs"] == 2
    assert aspects.tally(reports)["needs"]["in_failed_runs"] == 1


async def test_a_failed_run_of_an_older_agent_gets_no_report():
    row = await evaluation.run_case(Broken(), _case(90), on_aspects=False)

    assert (row["crashed"], row["failure"]) == (True, "run_failed")
    assert "aspect_report" not in row
    assert "aspects" not in row
