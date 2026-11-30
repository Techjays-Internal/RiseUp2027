from scheme_agent.data import load_schemes
from scheme_agent.personas import check_persona_offline, load_personas


def test_at_least_8_personas():
    assert len(load_personas()) >= 8


def test_persona_names_unique():
    names = [p.name for p in load_personas()]
    assert len(names) == len(set(names))


def test_every_persona_matches_expected_offline():
    schemes = load_schemes()
    for p in load_personas():
        missing, unexpected = check_persona_offline(p, schemes)
        assert not missing and not unexpected, f"{p.name}: missing={sorted(missing)} unexpected={sorted(unexpected)}"


def test_every_persona_has_story_and_expectation():
    for p in load_personas():
        assert len(p.story) > 40, p.name
        assert p.expected_eligible, p.name
