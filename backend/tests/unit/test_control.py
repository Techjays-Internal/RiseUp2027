import re

import pytest

from utility_driven_rag_agent.gathering.domain import control
from utility_driven_rag_agent.gathering.domain import needs
from utility_driven_rag_agent.gathering.domain import scoring

NUMBERS = scoring.ScoringConfig()
LEVELS = NUMBERS.level_likelihood
COST = NUMBERS.miss_cost
C = needs.NeedKind.COMMITMENTS
R = needs.NeedKind.REQUESTS
S = needs.NeedKind.STATE
HIGH = needs.Level.HIGH
MEDIUM = needs.Level.MEDIUM
LOW = needs.Level.LOW
NONE = needs.Level.NONE


def _lookup(
    query: str, *resolves: tuple[needs.NeedKind, needs.Level]
) -> control.Lookup:
    return control.Lookup(
        query=query,
        purpose=f"find {query}",
        resolves=[
            control.Chance(need=need, chance=chance)
            for need, chance in resolves
        ],
    )


def _plan(*lookups: control.Lookup, **levels: needs.Level) -> control.Plan:
    said = {kind.value: NONE for kind in needs.NeedKind} | levels
    return control.Plan(
        situation="A release is asked for.",
        known=["The trigger names 35,679 Dth/d."],
        gaps=["The volume agreed before."],
        lookups=list(lookups),
        **said,
    )


def _decision(
    *keep: str,
    step: control.Step = control.Step.STOP,
    planned: int | None = None,
    new: control.Lookup | None = None,
    support: tuple[control.Support, ...] = (),
) -> control.Decision:
    return control.Decision(
        keep=list(keep),
        support=list(support),
        contradictions=[],
        unanswered=[],
        step=step,
        planned=planned,
        new=new,
        reason="Because.",
    )


def _states(**levels: needs.Level) -> tuple[needs.NeedState, ...]:
    plan = _plan(**levels)
    return control.states(
        {kind: LEVELS[level] for kind, level in plan.levels().items()}, COST
    )


# --- The plan --------------------------------------------------------------


def test_a_checked_plan_keeps_what_the_model_asked_for() -> None:
    plan = _plan(
        _lookup("Boston Gas release 35,465", (S, HIGH)),
        _lookup("Sithe settlement", (C, LOW)),
        state=HIGH,
    )

    checked, notes = control.check_plan(plan, lookups=4)

    assert checked == plan
    assert notes == ()


def test_a_plan_is_cut_to_the_lookups_a_run_may_make() -> None:
    plan = _plan(*[_lookup(f"query {number}") for number in range(6)])

    checked, notes = control.check_plan(plan, lookups=4)

    assert [one.query for one in checked.lookups] == [
        "query 0",
        "query 1",
        "query 2",
        "query 3",
    ]
    assert notes == ("6 lookups planned, 4 allowed: the last 2 were left out",)


def test_a_lookup_without_a_query_or_a_repeated_one_is_left_out() -> None:
    plan = _plan(
        _lookup("  "),
        _lookup("Boston Gas"),
        _lookup("boston  gas"),
        _lookup("Sithe"),
    )

    checked, notes = control.check_plan(plan, lookups=4)

    assert [one.query for one in checked.lookups] == ["Boston Gas", "Sithe"]
    assert notes == (
        "lookup 1 had no query and was left out",
        "lookup 3 repeats a query and was left out",
    )


def test_a_lookup_serves_at_most_two_needs_and_none_it_cannot_find() -> None:
    plan = _plan(
        _lookup(
            "Boston Gas", (S, NONE), (C, HIGH), (C, LOW), (R, LOW), (S, LOW)
        )
    )

    checked, _ = control.check_plan(plan, lookups=4)

    assert [(one.need, one.chance) for one in checked.lookups[0].resolves] == [
        (C, HIGH),
        (R, LOW),
    ]


def test_the_fingerprint_changes_with_any_part_of_the_plan() -> None:
    plan = _plan(_lookup("Boston Gas", (S, HIGH)), state=HIGH)
    same = _plan(_lookup("Boston Gas", (S, HIGH)), state=HIGH)
    other_query = _plan(_lookup("Boston Gas 2001", (S, HIGH)), state=HIGH)
    other_level = _plan(_lookup("Boston Gas", (S, HIGH)), state=LOW)

    assert control.fingerprint(plan) == control.fingerprint(same)
    assert (
        len(
            {
                control.fingerprint(plan),
                control.fingerprint(other_query),
                control.fingerprint(other_level),
            }
        )
        == 3
    )


def test_lists_are_merged_best_of_each_first() -> None:
    merged = control.interleave([["a1", "a2", "a3"], ["b1"], ["c1", "c2"]])

    assert merged == [
        (0, "a1"),
        (1, "b1"),
        (2, "c1"),
        (0, "a2"),
        (2, "c2"),
        (0, "a3"),
    ]
    assert control.interleave([]) == []


# --- A decision ------------------------------------------------------------


def test_a_decision_cannot_keep_mail_the_lookup_did_not_show() -> None:
    asked = _decision("m-01", "m-99", "m-01", "m-02")

    decision, notes = control.check_decision(
        asked, candidates=["m-01", "m-02", "m-03"], remaining=[2]
    )

    assert decision.keep == ["m-01", "m-02"]
    assert notes == (
        "kept ids that this lookup did not show were dropped: m-99",
    )


def test_a_planned_step_must_name_an_open_lookup() -> None:
    asked = _decision(step=control.Step.PLANNED, planned=1)

    decision, notes = control.check_decision(
        asked, candidates=[], remaining=[2, 3]
    )

    assert (decision.step, decision.planned) == (control.Step.PLANNED, 2)
    assert notes == ("planned lookup 1 is not open: lookup 2 is next",)


def test_a_planned_step_with_nothing_open_is_a_stop() -> None:
    asked = _decision(step=control.Step.PLANNED, planned=2)

    decision, notes = control.check_decision(asked, candidates=[], remaining=[])

    assert decision.step is control.Step.STOP
    assert decision.planned is None
    assert notes == ("no planned lookup is open: taken as stop",)


def test_a_new_step_needs_a_lookup_that_has_not_run() -> None:
    ran = [_lookup("Boston Gas")]
    without = _decision(step=control.Step.NEW)
    repeated = _decision(step=control.Step.NEW, new=_lookup("boston gas"))
    fresh = _decision(step=control.Step.NEW, new=_lookup("Sithe  settlement"))

    first, first_notes = control.check_decision(
        without, candidates=[], remaining=[2], ran=ran
    )
    second, second_notes = control.check_decision(
        repeated, candidates=[], remaining=[2], ran=ran
    )
    third, third_notes = control.check_decision(
        fresh, candidates=[], remaining=[2], ran=ran
    )

    assert (first.step, first.planned, first.new) == (
        control.Step.PLANNED,
        2,
        None,
    )
    assert first_notes[0] == "step new without a lookup: taken as planned"
    assert (second.step, second.planned) == (control.Step.PLANNED, 2)
    assert second_notes[0] == (
        "the new lookup repeats one that ran: taken as planned"
    )
    assert third.step is control.Step.NEW
    assert third.new is not None
    assert third.new.query == "Sithe settlement"
    assert third_notes == ()


def test_no_step_but_stop_when_no_lookup_is_allowed() -> None:
    asked = _decision("m-01", step=control.Step.PLANNED, planned=2)

    decision, notes = control.check_decision(
        asked, candidates=["m-01"], remaining=[2], may_look_up=False
    )

    assert decision.step is control.Step.STOP
    assert decision.keep == ["m-01"]
    assert notes == (
        "step planned asked for, and no further lookup is allowed: "
        "taken as stop",
    )


# --- The advice ------------------------------------------------------------


def test_a_priority_worked_by_hand() -> None:
    # commitments: q 0.8 (high), L 10. state: q 0.5 (medium), L 6.
    now = _states(commitments=HIGH, state=MEDIUM)
    lookup = _lookup("Boston Gas", (C, HIGH), (S, LOW))

    got = control.priority(lookup, now, LEVELS)

    # 0.8 x 10 x (1 - 0) x 0.8  +  0.5 x 6 x (1 - 0) x 0.2  =  6.4 + 0.6
    assert got.value == pytest.approx(7.0)
    assert [(term.need, term.value) for term in got.terms] == [
        (C, pytest.approx(6.4)),
        (S, pytest.approx(0.6)),
    ]
    assert control.at_stake(now) == pytest.approx(0.8 * 10 + 0.5 * 6)


def test_a_need_the_lookup_does_not_serve_adds_nothing() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)

    got = control.priority(_lookup("Boston Gas", (R, HIGH)), now, LEVELS)

    # requests: q 0 (none), so 0 x 7 x 1 x 0.8.
    assert got.value == 0.0
    assert control.priority(_lookup("Boston Gas"), now, LEVELS).value == 0.0


def test_support_raises_coverage_and_lowers_the_priority() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)
    lookup = _lookup("Boston Gas", (C, HIGH), (S, LOW))

    after = control.observe(
        now, [control.Support(need=C, level=MEDIUM)], LEVELS
    )
    again = control.observe(
        after, [control.Support(need=C, level=MEDIUM)], LEVELS
    )

    by_need = {state.kind: state for state in after}
    # c becomes 1 - (1 - 0)(1 - 0.5).
    assert by_need[C].coverage == pytest.approx(0.5)
    assert by_need[S].coverage == 0.0
    # 0.8 x 10 x 0.5 x 0.8  +  0.6
    assert control.priority(lookup, after, LEVELS).value == pytest.approx(3.8)
    # c becomes 1 - (1 - 0.5)(1 - 0.5).
    assert {s.kind: s for s in again}[C].coverage == pytest.approx(0.75)
    assert control.at_stake(after) == pytest.approx(0.8 * 10 * 0.5 + 0.5 * 6)


def test_a_contradiction_leaves_the_need_as_open_as_it_was() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)

    after = control.observe(
        now,
        [
            control.Support(need=C, level=HIGH, contradicts=True),
            control.Support(need=S, level=HIGH),
        ],
        LEVELS,
    )

    by_need = {state.kind: state for state in after}
    assert by_need[C].coverage == 0.0
    assert by_need[S].coverage == pytest.approx(0.8)


def test_the_advice_text_shows_the_arithmetic_and_decides_nothing() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)
    open_lookups = [
        (2, _lookup("Boston Gas", (C, HIGH), (S, LOW))),
        (3, _lookup("Sithe", (S, HIGH))),
    ]

    given = control.advice(now, open_lookups, LEVELS)

    assert given.text.splitlines() == [
        control.ADVICE_HEADING,
        "Risk. Per need: how likely it matters x what a miss costs x the "
        "part not yet covered.",
        "  commitments: 0.80 x 10 x 1.00 = 8.00",
        "  requests: 0.00 x 7 x 1.00 = 0.00",
        "  state: 0.50 x 6 x 1.00 = 3.00",
        "  tone: 0.00 x 3 x 1.00 = 0.00",
        "  background: 0.00 x 1 x 1.00 = 0.00",
        "  still at stake in all: 11.00",
        "What each open planned lookup might take off that, by the "
        "chances given for it:",
        "  lookup 2: 7.00",
        "  lookup 3: 2.40",
    ]
    assert given.at_stake == pytest.approx(11.0)
    assert [one.number for one in given.lookups] == [2, 3]
    # Risk only. What is left to spend is told apart from it.
    assert "LEFT TO SPEND" not in given.text
    assert "tokens" not in given.text


def test_the_advice_is_shown_the_same_way_whatever_gave_the_numbers() -> None:
    open_lookups = [(2, _lookup("Boston Gas", (C, HIGH), (S, LOW)))]
    from_plan = control.advice(
        _states(commitments=HIGH, state=MEDIUM), open_lookups, LEVELS
    )
    drawn = control.random_levels(7, "m-90")
    from_seed = control.advice(
        control.states({kind: LEVELS[drawn[kind]] for kind in drawn}, COST),
        open_lookups,
        LEVELS,
    )
    from_model = control.advice(
        control.states(dict.fromkeys(needs.NeedKind, 0.37) | {C: 0.91}, COST),
        open_lookups,
        LEVELS,
    )

    def shape(text: str) -> str:
        return re.sub(r"\d+(\.\d+)?", "N", text)

    assert shape(from_plan.text) == shape(from_seed.text)
    assert shape(from_plan.text) == shape(from_model.text)


def test_what_is_left_to_spend_is_one_line_of_its_own() -> None:
    left = control.Left(lookups=2, decisions=1, evidence_tokens=640)

    assert left.text() == (
        "LEFT TO SPEND: 2 lookups, 1 decisions after this one, room for "
        "about 640 tokens of mail."
    )


def test_the_advised_lookup_is_the_highest_and_the_earlier_of_equals() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)
    given = control.advice(
        now,
        [
            (2, _lookup("a", (S, LOW))),
            (3, _lookup("b", (C, HIGH))),
            (4, _lookup("c", (C, HIGH))),
        ],
        LEVELS,
    )
    nothing = control.advice(now, [(2, _lookup("a", (R, HIGH)))], LEVELS)

    assert control.advised_number(given) == 3
    assert control.advised_number(nothing) is None
    assert control.advised_number(control.advice(now, [], LEVELS)) is None


def test_a_choice_against_the_advice_is_recorded_and_not_changed() -> None:
    now = _states(commitments=HIGH, state=MEDIUM)
    given = control.advice(
        now,
        [(2, _lookup("a", (S, LOW))), (3, _lookup("b", (C, HIGH)))],
        LEVELS,
    )
    nothing = control.advice(now, [], LEVELS)

    took = _decision(step=control.Step.PLANNED, planned=3)
    other = _decision(step=control.Step.PLANNED, planned=2)
    stopped = _decision(step=control.Step.STOP)

    assert control.followed(took, given) is True
    assert control.followed(other, given) is False
    assert control.followed(stopped, given) is False
    assert control.followed(stopped, nothing) is None


def test_random_levels_repeat_for_a_seed_and_differ_between_seeds() -> None:
    first = control.random_levels(3, "m-90")

    assert control.random_levels(3, "m-90") == first
    assert set(first) == set(needs.NeedKind)
    draws = {
        tuple(control.random_levels(seed, "m-90").values())
        for seed in range(20)
    }
    triggers = {
        tuple(control.random_levels(3, f"m-{number}").values())
        for number in range(20)
    }
    assert len(draws) > 10
    assert len(triggers) > 10


# --- The record ------------------------------------------------------------


def _record(*turns: control.Turn, plan: control.Plan) -> control.Record:
    return control.Record(
        plan=plan, plan_sha256=control.fingerprint(plan), turns=turns
    )


def _turn(number: int, lookup: control.Lookup, **more: object) -> control.Turn:
    return control.Turn.model_validate(
        {
            "number": number,
            "lookup": lookup,
            "origin": control.Origin.PLAN,
            "planned_number": number,
        }
        | more
    )


def test_a_record_that_matches_its_searches_has_no_problem() -> None:
    first = _lookup("Boston Gas")
    second = _lookup("Sithe")
    plan = _plan(first, second)
    record = _record(_turn(1, first), _turn(2, second), plan=plan)

    assert (
        control.plan_problems(record, ["Boston Gas", "Sithe"], adapts=False)
        == []
    )


def test_a_changed_plan_or_another_search_is_a_problem() -> None:
    first = _lookup("Boston Gas")
    second = _lookup("Sithe")
    plan = _plan(first, second)
    record = _record(_turn(1, first), _turn(2, second), plan=plan)
    changed = record.model_copy(update={"plan": _plan(first, _lookup("Other"))})

    def problems(one: control.Record, queries: list[str]) -> list[str]:
        return control.plan_problems(one, queries, adapts=False)

    assert "the plan does not match its fingerprint" in problems(
        changed, ["Boston Gas", "Sithe"]
    )
    assert problems(record, ["Boston Gas", "Sithe settlement"]) == [
        "the searches that ran are not the lookups recorded"
    ]
    assert problems(record, ["Boston Gas"]) == [
        "the searches that ran are not the lookups recorded"
    ]


def test_a_fixed_plan_that_ran_out_of_order_or_decided_is_a_problem() -> None:
    first = _lookup("Boston Gas")
    second = _lookup("Sithe")
    plan = _plan(first, second)
    swapped = _record(
        _turn(1, second, planned_number=2),
        _turn(2, first, planned_number=1),
        plan=plan,
    )
    decided = _record(_turn(1, first, decision=_decision()), plan=plan)

    def problems(
        one: control.Record, queries: list[str], adapts: bool
    ) -> list[str]:
        return control.plan_problems(one, queries, adapts=adapts)

    assert problems(swapped, ["Sithe", "Boston Gas"], False) == [
        "a fixed plan ran other lookups than its own, in order"
    ]
    # An arm that adapts may take its plan in another order.
    assert problems(swapped, ["Sithe", "Boston Gas"], True) == []
    assert problems(decided, ["Boston Gas"], False) == [
        "a fixed plan made a decision at lookup 1"
    ]


def test_kept_mail_the_controller_was_not_shown_is_a_problem() -> None:
    first = _lookup("Boston Gas")
    plan = _plan(first)
    record = _record(
        _turn(
            1,
            first,
            shown_ids=("m-01",),
            kept_ids=("m-01", "m-07"),
            kept_by=control.KeptBy.CONTROLLER,
        ),
        plan=plan,
    )

    assert control.plan_problems(record, ["Boston Gas"], adapts=True) == [
        "lookup 1 kept mail it did not show: m-07"
    ]


# --- The plan as the model fills it in --------------------------------------


def test_each_missing_thing_becomes_a_gap_and_its_lookup() -> None:
    reply = control.PlanReply(
        situation="A release is asked for.",
        commitments=NONE,
        requests=NONE,
        state=HIGH,
        tone=NONE,
        background=NONE,
        known=["The trigger names 35,679 Dth/d."],
        gaps=[
            control.Missing(
                missing="The volume agreed before.",
                query="Boston Gas 35,465",
                resolves=[control.Chance(need=S, chance=HIGH)],
            ),
            control.Missing(missing="Who agreed it.", query="", resolves=[]),
        ],
    )

    plan = reply.plan()
    checked, notes = control.check_plan(plan, lookups=4)

    assert plan.gaps == ["The volume agreed before.", "Who agreed it."]
    assert [(one.query, one.purpose) for one in plan.lookups] == [
        ("Boston Gas 35,465", "The volume agreed before."),
        ("", "Who agreed it."),
    ]
    # A missing thing without a search stays a gap. No lookup is made
    # for it, and the plan says so.
    assert len(checked.lookups) == 1
    assert checked.gaps == plan.gaps
    assert notes == ("lookup 2 had no query and was left out",)
    assert plan.levels()[S] is HIGH


def test_the_model_must_give_a_query_for_what_it_calls_missing() -> None:
    schema = control.Missing.model_json_schema()

    # The local model left out what it was allowed to leave out.
    assert set(schema["required"]) == {"missing", "query", "resolves"}
    assert "query" in control.Lookup.model_json_schema()["required"]


def test_a_reply_that_misses_nothing_plans_no_lookup() -> None:
    reply = control.PlanReply(
        situation="A thank you.",
        commitments=NONE,
        requests=NONE,
        state=NONE,
        tone=NONE,
        background=NONE,
        known=[],
        gaps=[],
    )

    assert reply.plan().lookups == []
    assert reply.plan().gaps == []


# --- The decision as the model fills it in -----------------------------------


def _reply(**changes: object) -> control.DecisionReply:
    fields: dict[str, object] = {
        "keep": ["m-01"],
        "support": [control.Support(need=S, level=HIGH)],
        "contradictions": [],
        "unanswered": ["Who agreed it?"],
        "reason": "Found.",
        "next": "stop",
        "new_query": "",
        "new_resolves": [],
    }
    return control.DecisionReply.model_validate(fields | changes)


def test_the_steps_offered_are_the_ones_that_can_be_carried_out() -> None:
    assert control.options([2, 3], may_look_up=True) == (
        "lookup 2",
        "lookup 3",
        "new",
        "stop",
    )
    # Nothing of the plan is open: a new search or a stop.
    assert control.options([], may_look_up=True) == ("new", "stop")
    # A ceiling allows no further lookup: only a stop.
    assert control.options([2, 3], may_look_up=False) == ("stop",)


def test_an_option_is_read_back_as_its_step() -> None:
    for option in control.options([1, 4], may_look_up=True):
        step, number = control.chosen(option)
        assert option == (
            control.lookup_option(number) if number is not None else step.value
        )
    assert control.chosen("lookup 4") == (control.Step.PLANNED, 4)
    assert control.chosen(" Stop ") == (control.Step.STOP, None)
    assert control.chosen("new") == (control.Step.NEW, None)
    # Not one of the steps: read as "go on with the plan".
    assert control.chosen("lookup two") == (control.Step.PLANNED, None)


def test_a_planned_step_carries_its_number() -> None:
    decision = _reply(next="lookup 3").decision()

    assert (decision.step, decision.planned, decision.new) == (
        control.Step.PLANNED,
        3,
        None,
    )
    assert decision.keep == ["m-01"]
    assert decision.unanswered == ["Who agreed it?"]


def test_a_new_step_carries_its_search_and_what_it_serves() -> None:
    decision = _reply(
        next="new",
        new_query="Sithe imbalance 531275",
        new_resolves=[control.Chance(need=C, chance=HIGH)],
        reason="The mail names contract 531275.",
    ).decision()

    assert decision.planned is None
    assert decision.new == control.Lookup(
        query="Sithe imbalance 531275",
        purpose="The mail names contract 531275.",
        resolves=[control.Chance(need=C, chance=HIGH)],
    )


def test_a_search_given_with_another_step_is_not_run() -> None:
    stop = _reply(new_query="Sithe").decision()
    planned = _reply(next="lookup 1", new_query="Sithe").decision()

    assert (stop.step, stop.planned, stop.new) == (
        control.Step.STOP,
        None,
        None,
    )
    assert (planned.planned, planned.new) == (1, None)


def test_a_new_step_without_a_search_falls_back_to_the_plan() -> None:
    decision = _reply(next="new").decision()

    checked, notes = control.check_decision(
        decision, candidates=["m-01"], remaining=[2, 3]
    )

    assert (checked.step, checked.planned) == (control.Step.PLANNED, 2)
    assert notes == (
        "step new without a lookup: taken as planned",
        "planned lookup None is not open: lookup 2 is next",
    )


def test_a_kept_id_written_with_its_heading_word_names_the_mail() -> None:
    decision = _reply(
        keep=["MESSAGE m-02", " m-01 ", "MESSAGE m-02", "message m-09"]
    ).decision()

    checked, notes = control.check_decision(
        decision, candidates=["m-01", "m-02", "m-03"], remaining=[]
    )

    # "MESSAGE m-02" is the mail m-02: the model copied the heading.
    assert checked.keep == ["m-02", "m-01"]
    # m-09 was not shown by this lookup, whatever stands before it.
    assert notes == (
        "kept ids that this lookup did not show were dropped: message m-09",
    )


def test_a_kept_entry_that_names_two_mails_or_none_names_nothing() -> None:
    decision = _reply(keep=["m-01 and m-02", "the first one", ""]).decision()

    checked, notes = control.check_decision(
        decision, candidates=["m-01", "m-02"], remaining=[]
    )

    assert checked.keep == []
    # The second note: the reply named support, and no mail is kept.
    assert len(notes) == 2
    assert notes[0].startswith("kept ids that this lookup did not show")
    assert notes[1] == "support named and no mail kept: dropped (state high)"
    assert checked.support == []


# --- After the CP3 review ----------------------------------------------------


def test_a_new_lookup_that_is_an_open_planned_one_is_that_planned_one() -> None:
    second = _lookup("Second  Search".replace("  ", " "))
    asked = _decision(step=control.Step.NEW, new=_lookup("second search"))

    decision, notes = control.check_decision(
        asked,
        candidates=[],
        remaining=[2, 3],
        ran=[_lookup("first")],
        open_lookups={2: second, 3: _lookup("third")},
    )

    assert (decision.step, decision.planned, decision.new) == (
        control.Step.PLANNED,
        2,
        None,
    )
    assert notes == ("the new lookup is planned lookup 2: taken as that one",)


def test_a_new_lookup_that_is_no_planned_one_stays_new() -> None:
    asked = _decision(step=control.Step.NEW, new=_lookup("something else"))

    decision, notes = control.check_decision(
        asked,
        candidates=[],
        remaining=[2],
        ran=[_lookup("first")],
        open_lookups={2: _lookup("second")},
    )

    assert decision.step is control.Step.NEW
    assert decision.new is not None
    assert decision.new.query == "something else"
    assert notes == ()


def test_a_planned_lookup_that_ran_is_no_twin_of_a_new_one() -> None:
    # Lookup 2 ran already: asking for it again is a repeat, and the
    # next open planned lookup is taken, as before.
    asked = _decision(step=control.Step.NEW, new=_lookup("second"))

    decision, notes = control.check_decision(
        asked,
        candidates=[],
        remaining=[3],
        ran=[_lookup("first"), _lookup("second")],
        open_lookups={3: _lookup("third")},
    )

    assert (decision.step, decision.planned) == (control.Step.PLANNED, 3)
    assert notes[0] == "the new lookup repeats one that ran: taken as planned"


def test_support_counts_only_when_mail_was_kept() -> None:
    high = control.Support(need=C, level=HIGH)

    nothing_shown, first = control.check_decision(
        _decision("m-02", support=(high,)), candidates=[], remaining=[]
    )
    not_shown, second = control.check_decision(
        _decision("m-99", support=(high,)), candidates=["m-02"], remaining=[]
    )
    kept, third = control.check_decision(
        _decision("m-02", support=(high,)), candidates=["m-02"], remaining=[]
    )

    assert nothing_shown.support == []
    assert not_shown.support == []
    dropped = "support named and no mail kept: dropped (commitments high)"
    assert first[-1] == dropped
    assert second[-1] == dropped
    assert kept.support == [high]
    assert third == ()
    # And so coverage stays where it was.
    start = control.states(
        {kind: 0.5 for kind in needs.NeedKind},
        {kind: COST[kind] for kind in needs.NeedKind},
    )
    for decision, covered in ((nothing_shown, 0.0), (not_shown, 0.0)):
        after = control.observe(start, decision.support, LEVELS)
        assert {one.kind: one.coverage for one in after}[C] == covered
    after = control.observe(start, kept.support, LEVELS)
    assert {one.kind: one.coverage for one in after}[C] == LEVELS[HIGH]


def _step(
    number: int,
    *,
    planned: int | None,
    advised: int | None = None,
    followed: bool | None = None,
) -> control.Turn:
    return control.Turn(
        number=number,
        lookup=_lookup(f"search {number}"),
        origin=control.Origin.PLAN,
        planned_number=planned,
        advised=advised,
        followed=followed,
    )


def test_an_advised_lookup_ran_when_the_next_lookup_is_that_one():
    turns = [
        _step(1, planned=1, advised=3, followed=True),
        _step(2, planned=3, advised=2, followed=True),
        _step(3, planned=2),
    ]

    assert control.ran_as_advised(turns) == 2


def test_an_advised_lookup_that_was_chosen_last_did_not_run():
    # The advice was followed twice. After the second time no lookup
    # ran: a ceiling came first.
    turns = [
        _step(1, planned=1, advised=3, followed=True),
        _step(2, planned=3, advised=2, followed=True),
    ]

    assert sum(1 for turn in turns if turn.followed) == 2
    assert control.ran_as_advised(turns) == 1


def test_another_lookup_after_the_advised_one_was_chosen_is_not_it():
    turns = [
        _step(1, planned=1, advised=3, followed=True),
        _step(2, planned=2),
    ]

    assert control.ran_as_advised(turns) == 0


def test_advice_that_was_not_followed_did_not_run_as_advised():
    turns = [
        _step(1, planned=1, advised=3, followed=False),
        _step(2, planned=3),
    ]

    assert control.ran_as_advised(turns) == 0
