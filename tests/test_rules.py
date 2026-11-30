from scheme_agent.rules import evaluate_rule, evaluate_scheme, match_all
from scheme_agent.state import Profile, Rule, Scheme


def scheme(id="s", eligibility=(), any_of=()):
    return Scheme(
        id=id,
        name=id,
        ministry="m",
        category="health",
        summary="s",
        benefit="b",
        eligibility=list(eligibility),
        any_of=[list(g) for g in any_of],
        required_documents=[],
        apply_url="https://example.gov.in/apply",
        source_url="https://example.gov.in/source",
    )


def test_eq_pass():
    assert evaluate_rule(Rule(field="gender", op="eq", value="female"), Profile(gender="female")) == "pass"


def test_lte_fail():
    assert evaluate_rule(Rule(field="annual_income_inr", op="lte", value=100000), Profile(annual_income_inr=250000)) == "fail"


def test_between_pass():
    assert evaluate_rule(Rule(field="age", op="between", value=[18, 40]), Profile(age=30)) == "pass"


def test_in_pass():
    assert evaluate_rule(Rule(field="social_category", op="in", value=["sc", "st"]), Profile(social_category="st")) == "pass"


def test_is_true_fail():
    assert evaluate_rule(Rule(field="is_farmer", op="is_true", value=True), Profile(is_farmer=False)) == "fail"


def test_unknown_field_is_unknown():
    assert evaluate_rule(Rule(field="age", op="gte", value=60), Profile()) == "unknown"


def test_all_pass_is_eligible():
    s = scheme(eligibility=[Rule(field="age", op="gte", value=18), Rule(field="is_farmer", op="is_true", value=True)])
    r = evaluate_scheme(s, Profile(age=40, is_farmer=True))
    assert r.status == "eligible"
    assert r.passed == ["age", "is_farmer"]
    assert r.failed == [] and r.unknown_fields == []


def test_one_fail_is_not_eligible():
    s = scheme(eligibility=[Rule(field="age", op="gte", value=18), Rule(field="is_farmer", op="is_true", value=True)])
    r = evaluate_scheme(s, Profile(age=40, is_farmer=False))
    assert r.status == "not_eligible"
    assert r.failed == ["is_farmer"]


def test_one_unknown_no_fail_is_maybe_and_lists_field():
    s = scheme(eligibility=[Rule(field="age", op="gte", value=18), Rule(field="is_farmer", op="is_true", value=True)])
    r = evaluate_scheme(s, Profile(age=40))
    assert r.status == "maybe"
    assert r.unknown_fields == ["is_farmer"]


def test_empty_profile_all_maybe():
    schemes = [
        scheme("a", eligibility=[Rule(field="age", op="gte", value=18)]),
        scheme("b", eligibility=[Rule(field="is_bpl", op="is_true", value=True)]),
    ]
    results = match_all(schemes, Profile())
    assert [r.status for r in results] == ["maybe", "maybe"]


def test_any_of_one_pass_is_pass():
    s = scheme(any_of=[[Rule(field="is_farmer", op="is_true", value=True), Rule(field="is_street_vendor", op="is_true", value=True)]])
    r = evaluate_scheme(s, Profile(is_farmer=False, is_street_vendor=True))
    assert r.status == "eligible"


def test_any_of_unknown_and_fail_is_unknown():
    s = scheme(any_of=[[Rule(field="is_farmer", op="is_true", value=True), Rule(field="is_street_vendor", op="is_true", value=True)]])
    r = evaluate_scheme(s, Profile(is_farmer=False))
    assert r.status == "maybe"
    assert r.unknown_fields == ["is_street_vendor"]


def test_any_of_all_fail_is_not_eligible():
    s = scheme(any_of=[[Rule(field="is_farmer", op="is_true", value=True), Rule(field="is_street_vendor", op="is_true", value=True)]])
    r = evaluate_scheme(s, Profile(is_farmer=False, is_street_vendor=False))
    assert r.status == "not_eligible"


def test_match_all_sorted():
    schemes = [
        scheme("no", eligibility=[Rule(field="age", op="gte", value=60)]),
        scheme("maybe", eligibility=[Rule(field="is_bpl", op="is_true", value=True)]),
        scheme("yes", eligibility=[Rule(field="age", op="gte", value=18)]),
    ]
    results = match_all(schemes, Profile(age=30))
    assert [r.scheme_id for r in results] == ["yes", "maybe", "no"]
