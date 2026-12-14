import pathlib

import pytest

from utility_driven_rag_agent.gathering.application import compilation
from utility_driven_rag_agent.gathering.application import extraction
from utility_driven_rag_agent.gathering.domain import mail
from utility_driven_rag_agent.gathering.domain import memory
from utility_driven_rag_agent.gathering.infrastructure import compile_files

OWNER = "chris.germany@enron.com"
VERSION = extraction.COMPILER_VERSION


def _mail(number: int, body: str, *, thread: str = "t-pay") -> mail.Message:
    return mail.Message(
        id=f"m-{number}",
        thread_id=thread,
        sent_at=f"2002-06-{number:02d}T12:00:00Z",
        sender="ed.mcmichael@enron.com",
        to=(OWNER,),
        cc=(),
        subject="Payment to Dominion",
        body=body,
        quoted="",
    )


YES = _mail(7, "Yes, pay Dominion $10,334.67.")
NO = _mail(12, "No - do not pay Dominion the $10,334.67.")
NOTE = _mail(9, "Thanks, see you Monday.", thread="t-other")


def _raw(quote: str, text: str, change: str = "none") -> extraction.RawClaim:
    return extraction.RawClaim.model_validate(
        {
            "kind": "decision",
            "text": text,
            "quote": quote,
            "label": "observed",
            "people": [],
            "organizations": ["Dominion"],
            "projects": [],
            "contract_ids": [],
            "valid_from": "",
            "valid_to": "",
            "change": change,
        }
    )


ANSWERS = {
    "m-7": [_raw("Yes, pay Dominion $10,334.67.", "Ed approved $10,334.67.")],
    "m-12": [
        _raw(
            "No - do not pay Dominion the $10,334.67.",
            "Ed refused the $10,334.67.",
            "cancels",
        )
    ],
    "m-9": [],
}


class Extractor:
    """ClaimExtractor that answers per mail, and fails for chosen mails."""

    def __init__(self, failing: set[str] | None = None) -> None:
        self.failing = failing or set()
        self.seen: list[str] = []

    async def extract(
        self, system: str, prompt: str, *, output_tokens: int
    ) -> extraction.Extracted:
        message_id = prompt.split()[1].rstrip(",")
        self.seen.append(message_id)
        if message_id in self.failing:
            return extraction.Extracted(
                extraction=None,
                call=extraction.ModelCall(
                    name=extraction.EXTRACTOR,
                    requests=3,
                    input_tokens=300,
                    output_tokens=0,
                    seconds=9.0,
                    error="TimeoutError: x",
                ),
            )
        return extraction.Extracted(
            extraction=extraction.RawExtraction(
                claims=ANSWERS[message_id], aliases=[]
            ),
            call=extraction.ModelCall(
                name=extraction.EXTRACTOR,
                requests=1,
                input_tokens=100,
                output_tokens=20,
                seconds=2.0,
            ),
        )


class Linker:
    """ChangeLinker that withdraws the first earlier fact it is shown."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def link(self, system: str, prompt: str) -> extraction.Linked:
        self.prompts.append(prompt)
        return extraction.Linked(
            links=extraction.RawLinks(replaces=[], withdraws=[1]),
            call=extraction.ModelCall(
                name=extraction.LINKER,
                requests=1,
                input_tokens=50,
                output_tokens=5,
                seconds=0.5,
            ),
        )


class Ticks:
    """Clock that moves one second each time it is read."""

    def __init__(self) -> None:
        self._now = 0.0

    def now(self) -> float:
        self._now += 1.0
        return self._now


class Run:
    """One store with a compiler on fakes that count their calls."""

    def __init__(self, root: pathlib.Path) -> None:
        self.store = compile_files.FileCompileStore(root)
        self.extractor = Extractor()
        self.linker = Linker()
        self.compiler = extraction.Compiler(
            self.extractor,
            self.linker,
            owner=OWNER,
            mailbox="germany-c",
            access_scope="owner",
        )

    async def go(self, *messages: mail.Message) -> compilation.Report:
        return await compilation.compile_batch(
            messages, self.compiler, self.store, clock=Ticks()
        )

    def memory(self) -> compilation.Memory:
        return compilation.assemble(
            VERSION, self.store.extracted(VERSION), self.store.links(VERSION)
        )


@pytest.fixture
def run(tmp_path: pathlib.Path) -> Run:
    return Run(tmp_path)


async def test_a_run_reads_every_mail_oldest_first_and_reports_it(run: Run):
    report = await run.go(NO, NOTE, YES)

    assert run.extractor.seen == ["m-7", "m-9", "m-12"]
    assert (report.asked, report.completed, report.reused) == (3, 3, 0)
    assert (report.failed, report.without_claims, report.claims) == (0, 1, 2)
    assert (report.marked, report.links_asked, report.links_made) == (1, 1, 1)
    assert (report.calls, report.requests, report.retries) == (4, 4, 0)
    assert (report.input_tokens, report.output_tokens) == (350, 65)
    assert report.model_seconds == 6.5
    assert report.seconds_per_completed == report.read_seconds / 3


async def test_a_second_run_skips_completed_work(run: Run):
    await run.go(YES, NOTE, NO)
    before = run.memory()

    report = await run.go(YES, NOTE, NO)

    assert run.extractor.seen == ["m-7", "m-9", "m-12"]
    assert len(run.linker.prompts) == 1
    assert (report.reused, report.completed, report.calls) == (3, 0, 0)
    assert report.links_reused == 1
    assert report.seconds_per_completed is None
    assert run.memory() == before


async def test_a_mail_with_no_claims_is_done_and_is_not_read_again(run: Run):
    await run.go(NOTE)

    report = await run.go(NOTE)

    assert run.extractor.seen == ["m-9"]
    assert report.reused == 1
    assert run.memory().message_ids == ("m-9",)
    assert run.memory().claims == ()


async def test_a_stopped_run_goes_on_where_it_stopped(run: Run):
    await run.go(YES)

    report = await run.go(YES, NOTE, NO)

    assert run.extractor.seen == ["m-7", "m-9", "m-12"]
    assert (report.reused, report.completed) == (1, 2)


async def test_a_failed_mail_is_tried_again_and_the_rest_is_not(run: Run):
    run.extractor.failing = {"m-12"}
    first = await run.go(YES, NO)
    assert (first.completed, first.failed) == (1, 1)
    assert first.failed_ids == ("m-12",)
    assert (first.requests, first.retries) == (4, 2)
    assert run.memory().message_ids == ("m-7",)

    run.extractor.failing = set()
    second = await run.go(YES, NO)

    assert run.extractor.seen == ["m-7", "m-12", "m-12"]
    assert (second.reused, second.completed, second.failed) == (1, 1, 0)
    assert run.memory().message_ids == ("m-12", "m-7")


async def test_a_mail_whose_text_changed_is_read_again(run: Run):
    await run.go(YES)
    edited = YES.model_copy(update={"subject": "Payment to Dominion (2)"})

    report = await run.go(edited)

    assert run.extractor.seen == ["m-7", "m-7"]
    assert (report.reused, report.completed) == (0, 1)


async def test_work_of_another_compiler_version_is_not_reused(run: Run):
    await run.go(YES)
    old = run.store.extracted(VERSION)[0]
    other = compile_files.FileCompileStore(run.store.folder("x").parent)
    other.save_extracted(old.model_copy(update={"compiler_version": "other-1"}))

    assert [one.message_id for one in run.store.extracted("other-1")] == ["m-7"]
    assert run.store.extracted("other-2") == []
    assert len(run.store.extracted(VERSION)) == 1


async def test_the_change_is_linked_and_the_memory_shows_it(run: Run):
    await run.go(YES, NO)

    found = run.memory()
    approval, refusal = found.claims

    assert refusal.cancels == (approval.claim_id,)
    status = memory.statuses(
        found.claims,
        mailbox="germany-c",
        access_scopes=("owner",),
        cutoff="2002-06-13T00:00:00Z",
    )
    assert status[approval.claim_id] is memory.ClaimStatus.CANCELLED
    # Before the refusal was sent, the approval still stood.
    earlier = memory.statuses(
        found.claims,
        mailbox="germany-c",
        access_scopes=("owner",),
        cutoff=NO.sent_at,
    )
    assert earlier[approval.claim_id] is memory.ClaimStatus.ACTIVE


async def test_older_mail_compiled_later_still_gets_linked(run: Run):
    first = await run.go(NO)
    assert (first.marked, first.links_asked) == (1, 0)
    assert run.memory().claims[0].cancels == ()

    second = await run.go(YES)

    assert (second.links_asked, second.links_made) == (1, 1)
    approval, refusal = run.memory().claims
    assert refusal.cancels == (approval.claim_id,)


async def test_a_killed_write_loses_only_the_mail_it_was_on(run: Run):
    await run.go(YES, NOTE)
    path = run.store.folder(VERSION) / "extracted.jsonl"
    whole = path.read_text("utf-8")
    path.write_text(whole + '{"message_id": "m-12", "source_ha', "utf-8")

    report = await run.go(YES, NOTE, NO)

    assert (report.reused, report.completed) == (2, 1)
    assert run.memory().message_ids == ("m-12", "m-7", "m-9")


def test_a_broken_line_in_the_middle_is_an_error(tmp_path: pathlib.Path):
    store = compile_files.FileCompileStore(tmp_path)
    folder = store.folder(VERSION)
    folder.mkdir(parents=True)
    (folder / "extracted.jsonl").write_text('{"broken\n{}\n', "utf-8")

    with pytest.raises(compile_files.CorruptStoreError):
        store.extracted(VERSION)


# --- Are the saved link answers the ones the stored claims need? ----------


def _state(run: Run) -> compilation.LinkState:
    return compilation.link_state(
        VERSION,
        run.store.extracted(VERSION),
        run.store.links(VERSION),
        run.compiler,
    )


async def test_after_a_full_run_no_link_question_is_open(run: Run):
    await run.go(YES, NOTE, NO)

    state = _state(run)

    assert state.settled
    assert (state.marked, state.with_candidates) == (1, 1)
    assert (state.open, state.failed, state.stray) == ((), (), ())
    # Looking asked the model nothing.
    assert len(run.linker.prompts) == 1


async def test_a_change_with_nothing_earlier_to_choose_from_is_not_open(
    run: Run,
):
    await run.go(NO)

    state = _state(run)

    assert state.settled
    assert (state.marked, state.with_candidates) == (1, 0)


async def test_a_change_never_asked_about_is_open(run: Run):
    await run.go(YES, NO)
    refusal = run.memory().claims[1]
    (run.store.folder(VERSION) / "links.jsonl").write_text("", "utf-8")

    state = _state(run)

    assert not state.settled
    assert state.open == (refusal.claim_id,)
    assert state.failed == ()


async def test_an_answer_for_other_candidates_leaves_the_question_open(
    run: Run,
):
    await run.go(YES, NO)
    refusal = run.memory().claims[1]
    # The saved answer was given for another list than the one shown now.
    other = [
        link.model_copy(update={"offered": ("c-another",)})
        for link in run.store.links(VERSION)
    ]

    state = compilation.link_state(
        VERSION, run.store.extracted(VERSION), other, run.compiler
    )

    assert state.open == (refusal.claim_id,)
    assert state.failed == ()


async def test_a_link_call_that_failed_leaves_the_question_open(run: Run):
    # The refusal is linked while the approval is its only candidate.
    await run.go(YES, NO)
    refusal = run.memory().claims[1]
    assert _state(run).settled
    # An earlier approval turns up afterwards, so the refusal is asked
    # about again, and this time the linking call fails.
    earlier = _mail(5, "Yes, pay Dominion $9,000.00.")
    ANSWERS["m-5"] = [
        _raw("Yes, pay Dominion $9,000.00.", "Ed approved $9,000.00.")
    ]
    try:
        report = await compilation.compile_batch(
            [earlier],
            extraction.Compiler(
                run.extractor,
                FailingLinker(),
                owner=OWNER,
                mailbox="germany-c",
                access_scope="owner",
            ),
            run.store,
            clock=Ticks(),
        )
    finally:
        del ANSWERS["m-5"]
    assert report.links_failed == 1

    state = _state(run)

    assert state.open == (refusal.claim_id,)
    assert state.failed == (refusal.claim_id,)
    assert not state.settled


class FailingLinker:
    async def link(self, system: str, prompt: str) -> extraction.Linked:
        return extraction.Linked(
            links=None,
            call=extraction.ModelCall(
                name=extraction.LINKER,
                requests=3,
                input_tokens=50,
                output_tokens=0,
                seconds=0.5,
                error="TimeoutError: x",
            ),
        )


async def test_a_saved_link_the_walk_would_not_ask_about_is_stray(run: Run):
    await run.go(YES, NO)
    saved = run.store.extracted(VERSION)
    # The same readings, but the refusal is no longer marked as a change.
    unmarked = [one.model_copy(update={"marked": {}}) for one in saved]

    state = compilation.link_state(
        VERSION, unmarked, run.store.links(VERSION), run.compiler
    )

    assert state.settled
    assert state.marked == 0
    assert len(state.stray) == 1
