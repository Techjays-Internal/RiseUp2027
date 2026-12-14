import pydantic
import pytest

from utility_driven_rag_agent.gathering.domain import budgets


def _model(step: str, **fields: object) -> budgets.Charge:
    values: dict[str, object] = {
        "step_id": step,
        "kind": budgets.ChargeKind.MODEL,
        "name": "gemma",
        "requests": 1,
    }
    return budgets.Charge.model_validate(values | fields)


def _retrieval(step: str) -> budgets.Charge:
    return budgets.Charge(
        step_id=step, kind=budgets.ChargeKind.RETRIEVAL, requests=1
    )


def _after(*charges: budgets.Charge, **ceilings: object) -> budgets.Ledger:
    ledger = budgets.Ledger(ceilings=budgets.Ceilings.model_validate(ceilings))
    for charge in charges:
        ledger = ledger.charge(charge)
    return ledger


def test_the_defaults_are_the_five_ceilings_of_the_adr():
    ceilings = budgets.Ceilings()

    assert ceilings.retrieval_requests == 4
    assert ceilings.evidence_tokens == 2000
    assert ceilings.model_requests == 6
    assert ceilings.total_tokens == 30000
    assert ceilings.elapsed_seconds == 120.0


def test_estimate_rounds_up():
    full = "a" * budgets.CHARS_PER_TOKEN
    assert budgets.estimate_tokens("") == 0
    assert budgets.estimate_tokens("a") == 1
    assert budgets.estimate_tokens(full) == 1
    assert budgets.estimate_tokens(full + "a") == 2
    assert budgets.estimate_tokens(full * 2000) == 2000


# --- Retrieval requests -------------------------------------------------


def test_the_fourth_retrieval_may_start_and_the_fifth_may_not():
    three = _after(*(_retrieval(f"r{i}") for i in range(3)))
    four = three.charge(_retrieval("r3"))

    assert three.refuse(budgets.Operation.RETRIEVAL, elapsed_seconds=0) is None
    refusal = four.refuse(budgets.Operation.RETRIEVAL, elapsed_seconds=0)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.RETRIEVAL_REQUESTS


# --- Evidence tokens, compiled memory included ----------------------------


def test_evidence_fits_exactly_at_the_ceiling_and_not_one_token_over():
    ledger = _after(
        budgets.Charge(
            step_id="memory",
            kind=budgets.ChargeKind.MEMORY,
            evidence_tokens=600,
        ),
        budgets.Charge(
            step_id="pack",
            kind=budgets.ChargeKind.EVIDENCE,
            evidence_tokens=1000,
        ),
    )

    assert ledger.evidence_tokens == 1600
    assert ledger.memory_tokens == 600
    assert ledger.evidence_room() == 400
    assert ledger.refuse_evidence(400) is None
    refusal = ledger.refuse_evidence(401)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.EVIDENCE_TOKENS


def test_the_memory_read_is_not_a_retrieval_request():
    ledger = _after(
        budgets.Charge(
            step_id="memory",
            kind=budgets.ChargeKind.MEMORY,
            evidence_tokens=600,
        )
    )

    assert ledger.retrieval_requests == 0


# --- Model requests, and the share held back for the writer ---------------


def test_the_writer_share_is_closed_to_other_model_calls():
    five = _after(*(_model(f"m{i}") for i in range(5)))

    refusal = five.refuse(budgets.Operation.MODEL, elapsed_seconds=0)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.MODEL_REQUESTS
    assert five.refuse(budgets.Operation.WRITER, elapsed_seconds=0) is None


def test_the_fifth_model_call_may_start_before_the_writer():
    four = _after(*(_model(f"m{i}") for i in range(4)))

    assert four.refuse(budgets.Operation.MODEL, elapsed_seconds=0) is None


def test_the_seventh_model_request_may_never_start():
    six = _after(*(_model(f"m{i}") for i in range(6)))

    refusal = six.refuse(budgets.Operation.WRITER, elapsed_seconds=0)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.MODEL_REQUESTS


def test_retries_count_as_requests():
    ledger = _after(_model("controller", requests=3))

    assert ledger.model_requests == 3


# --- Total tokens -----------------------------------------------------


def test_tokens_fit_exactly_at_what_is_open_and_not_one_over():
    used = _after(_model("m0", input_tokens=20000, output_tokens=1000))

    def ask(operation: budgets.Operation, tokens: int):
        return used.refuse(
            operation, elapsed_seconds=0, input_tokens=tokens, output_tokens=0
        )

    # 30,000 less 6,000 held for the writer leaves 3,000 for other calls.
    assert ask(budgets.Operation.MODEL, 3000) is None
    refusal = ask(budgets.Operation.MODEL, 3001)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.TOTAL_TOKENS
    assert ask(budgets.Operation.WRITER, 8192) is None


def test_the_writer_cannot_pass_the_total_either():
    used = _after(
        _model("m0", input_tokens=25000, output_tokens=0),
        total_tokens=30000,
    )

    refusal = used.refuse(
        budgets.Operation.WRITER,
        elapsed_seconds=0,
        input_tokens=4000,
        output_tokens=1001,
    )

    assert refusal is not None
    assert refusal.resource is budgets.Resource.TOTAL_TOKENS


# --- Elapsed time -------------------------------------------------------


def test_time_closes_for_other_work_before_it_closes_for_the_writer():
    ledger = budgets.Ledger()

    assert ledger.refuse(budgets.Operation.MODEL, elapsed_seconds=89.9) is None
    refusal = ledger.refuse(budgets.Operation.MODEL, elapsed_seconds=90.0)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.ELAPSED_SECONDS
    assert (
        ledger.refuse(budgets.Operation.WRITER, elapsed_seconds=119.9) is None
    )
    late = ledger.refuse(budgets.Operation.WRITER, elapsed_seconds=120.0)
    assert late is not None
    assert late.resource is budgets.Resource.ELAPSED_SECONDS


def test_after_the_writer_nothing_is_held_back():
    ledger = _after(_model("writer", writer=True))

    assert ledger.refuse(budgets.Operation.MODEL, elapsed_seconds=100.0) is None


# --- Each model's own context ---------------------------------------------


def test_a_request_larger_than_the_model_reads_is_refused():
    ledger = budgets.Ledger(
        contexts=budgets.ContextLimits(by_name={"d3": 4096}, default=8192)
    )

    def ask(name: str, tokens: int):
        return ledger.refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=0,
            name=name,
            input_tokens=tokens,
            output_tokens=96,
        )

    assert ask("d3", 4000) is None
    refusal = ask("d3", 4001)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.CONTEXT
    assert ask("gemma", 4001) is None


# --- Money ----------------------------------------------------------------


def test_local_work_costs_nothing_and_still_counts():
    ledger = _after(_model("m0", input_tokens=5000, output_tokens=500))

    assert ledger.cost == 0.0
    assert ledger.usage().total_tokens == 5500


def test_a_monetary_cap_stops_the_call_that_would_pass_it():
    rates = budgets.Rates(
        by_name={
            "paid": budgets.Rate(input_per_million=1.0, output_per_million=2.0)
        }
    )
    ledger = budgets.Ledger(
        ceilings=budgets.Ceilings(
            monetary_cap=0.01, total_tokens=10_000_000, writer_tokens=0
        ),
        rates=rates,
        contexts=budgets.ContextLimits(default=10_000_000),
    ).charge(_model("m0", name="paid", input_tokens=4000, output_tokens=1000))

    assert ledger.cost == pytest.approx(0.006)

    def ask(tokens: int):
        return ledger.refuse(
            budgets.Operation.MODEL,
            elapsed_seconds=0,
            name="paid",
            input_tokens=tokens,
            output_tokens=0,
        )

    assert ask(4000) is None
    refusal = ask(4001)
    assert refusal is not None
    assert refusal.resource is budgets.Resource.MONEY


# --- Retried activities ---------------------------------------------------


def test_charging_one_step_twice_changes_nothing():
    once = _after(_retrieval("r0"), _model("m0", input_tokens=100))
    twice = once.charge(_retrieval("r0")).charge(_model("m0", input_tokens=100))

    assert twice == once
    assert twice.retrieval_requests == 1
    assert twice.total_tokens == 100


def test_a_failed_attempt_is_charged_and_marked():
    ledger = _after(
        _model("d3", name="d3", requests=1, degraded=True, note="timeout")
    )

    usage = ledger.usage()
    assert usage.model_requests == 1
    assert usage.degraded_steps == 1


def test_embedding_work_is_traced_outside_the_model_ceiling():
    ledger = _after(
        budgets.Charge(
            step_id="embed",
            kind=budgets.ChargeKind.EMBEDDING,
            name="embeddinggemma",
            requests=1,
            input_tokens=200,
            seconds=0.2,
        )
    )

    usage = ledger.usage()
    assert usage.model_requests == 0
    assert usage.total_tokens == 0
    assert usage.embedding_requests == 1
    assert usage.embedding_tokens == 200


def test_the_writer_share_must_fit_inside_the_ceilings():
    with pytest.raises(pydantic.ValidationError):
        budgets.Ceilings(model_requests=1, writer_requests=2)
    with pytest.raises(pydantic.ValidationError):
        budgets.Ceilings(total_tokens=1000, writer_tokens=2000)
    with pytest.raises(pydantic.ValidationError):
        budgets.Ceilings(elapsed_seconds=10, writer_seconds=10)


# --- Attempts of one model call ----------------------------------------------


def test_a_call_gets_three_attempts_when_there_is_room():
    ledger = _after(_model("plan"))

    assert ledger.attempts(budgets.Operation.MODEL) == 3
    assert ledger.attempts(budgets.Operation.WRITER) == 3


def test_a_retry_may_not_use_the_request_held_back_for_the_writer():
    # Four of six used. One is the writer's: one attempt is open.
    ledger = _after(*(_model(f"call-{one}") for one in range(4)))

    assert ledger.refuse(budgets.Operation.MODEL, elapsed_seconds=0) is None
    assert ledger.attempts(budgets.Operation.MODEL) == 1
    # The writer itself may use what is left, its own request included.
    assert ledger.attempts(budgets.Operation.WRITER) == 2


def test_the_writer_gets_one_attempt_when_one_request_is_left():
    ledger = _after(*(_model(f"call-{one}") for one in range(5)))

    assert ledger.attempts(budgets.Operation.MODEL) == 0
    assert ledger.attempts(budgets.Operation.WRITER) == 1


def test_attempts_are_held_to_the_tokens_left_too():
    spent = _model("plan", input_tokens=20000, output_tokens=1000)
    ledger = _after(spent)

    # 30,000 less the writer's 6,000 less 21,000 used: 3,000 open.
    assert (
        ledger.attempts(
            budgets.Operation.MODEL, input_tokens=1000, output_tokens=500
        )
        == 2
    )
    assert (
        ledger.attempts(
            budgets.Operation.MODEL, input_tokens=2500, output_tokens=500
        )
        == 1
    )
    # The writer has its share on top: 9,000 open.
    assert (
        ledger.attempts(
            budgets.Operation.WRITER, input_tokens=4000, output_tokens=1500
        )
        == 1
    )


def test_a_retrieval_is_not_retried():
    assert budgets.Ledger().attempts(budgets.Operation.RETRIEVAL) == 0
