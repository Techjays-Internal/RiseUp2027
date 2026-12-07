import pytest

from standup_copilot.domain.rules.meetings import meeting_slug, resolve_meeting


@pytest.mark.parametrize(
    "title,slug",
    [
        ("Globex <> Daily Standup", "globex-daily-standup"),
        ("Acme Standup", "acme-standup"),
        ("  Weird--Title!! ", "weird-title"),
    ],
)
def test_meeting_slug(title, slug):
    assert meeting_slug(title) == slug


def test_resolve_meeting_alias_case_insensitive():
    aliases = {"Acme Update Standup": "acme-standup"}
    assert resolve_meeting("acme update standup", aliases) == "acme-standup"


def test_resolve_meeting_falls_back_to_slug():
    assert resolve_meeting("Larkspur Sync", {"Other": "x"}) == "larkspur-sync"


import pytest as _pytest

from standup_copilot.domain.rules.meetings import is_valid_slug


@_pytest.mark.parametrize("slug,ok", [
    ("acme-standup", True), ("a1", True), ("", False), ("../x", False),
    ("/abs", False), ("A", False), ("a b", False), ("a.b", False), ("a\n", False),
])
def test_is_valid_slug(slug, ok):
    assert is_valid_slug(slug) is ok
