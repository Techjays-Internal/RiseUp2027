from scheme_agent.data import load_schemes, validate_schemes
from scheme_agent.state import Profile, Rule, Scheme


def test_loads_at_least_25_schemes():
    assert len(load_schemes()) >= 25


def test_all_rule_fields_exist_on_profile():
    fields = set(Profile.model_fields)
    for s in load_schemes():
        for r in s.eligibility:
            assert r.field in fields, f"{s.id}: {r.field}"
        for g in s.any_of:
            for r in g:
                assert r.field in fields, f"{s.id}: {r.field}"


def test_every_scheme_has_source_url_and_apply_url():
    for s in load_schemes():
        assert s.source_url.startswith("https://") and ".gov.in" in s.source_url, s.id
        assert s.apply_url.startswith("https://"), s.id


def test_ids_unique():
    ids = [s.id for s in load_schemes()]
    assert len(ids) == len(set(ids))


def test_every_scheme_has_at_least_one_rule():
    for s in load_schemes():
        assert s.eligibility or s.any_of, s.id


def test_validate_passes_on_shipped_data():
    assert validate_schemes(load_schemes()) == []


def test_validate_rejects_unknown_field():
    bad = Scheme(
        id="bad", name="bad", ministry="m", category="health", summary="s", benefit="b",
        eligibility=[Rule(field="shoe_size", op="gte", value=1)],
        apply_url="https://x.gov.in", source_url="https://x.gov.in",
    )
    problems = validate_schemes([bad])
    assert any("shoe_size" in p for p in problems)
