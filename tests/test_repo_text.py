import json
import shutil
from pathlib import Path

import pytest

from agent.repo_text import apply_arb_change, find_text

DEMO = Path(__file__).resolve().parent.parent / "demo_app"


@pytest.fixture
def app(tmp_path):
    dst = tmp_path / "app"
    (dst / "lib" / "l10n").mkdir(parents=True)
    for f in ("app_en.arb", "app_es.arb"):
        shutil.copy(DEMO / "lib" / "l10n" / f, dst / "lib" / "l10n" / f)
    shutil.copy(DEMO / "lib" / "main.dart", dst / "lib" / "main.dart")
    return dst


def _en(app):
    return json.loads((app / "lib/l10n/app_en.arb").read_text(encoding="utf-8"))


def test_find_by_key(app):
    hits = find_text(app, "onboardingTitle")
    assert hits == [{"key": "onboardingTitle", "file": "lib/l10n/app_en.arb", "line": hits[0]["line"],
                     "text": "Start your journey", "kind": "arb"}]


def test_find_by_wording_case_insensitive(app):
    assert [h["key"] for h in find_text(app, "unlock pulse")] == ["paywallHeadline"]


def test_find_hardcoded(app):
    hits = find_text(app, "Invite a friend")
    assert len(hits) == 1 and hits[0]["kind"] == "hardcoded" and hits[0]["key"] is None
    assert hits[0]["file"] == "lib/main.dart"


def test_ambiguous_wording_returns_multiple(app):
    assert len(find_text(app, "start")) >= 2  # "Start your journey", "Start free trial"


def test_apply_updates_text_and_pointer(app):
    stale = apply_arb_change(app, "paywallHeadline", "Feel better with Pulse Plus", "D-0007")
    en = _en(app)
    assert en["paywallHeadline"] == "Feel better with Pulse Plus"
    assert "D-0007" in en["@paywallHeadline"]["description"]
    assert stale == ["es"]
    es = json.loads((app / "lib/l10n/app_es.arb").read_text(encoding="utf-8"))
    assert "needs translation (D-0007)" in es["@paywallHeadline"]["description"]


def test_unicode_and_quotes_roundtrip(app):
    apply_arb_change(app, "ctaSkip", 'Not now — "later" ✨', "D-0008")
    assert _en(app)["ctaSkip"] == 'Not now — "later" ✨'


def test_placeholder_drop_refused(app):
    with pytest.raises(ValueError, match="placeholder"):
        apply_arb_change(app, "homeGreeting", "Hi there", "D-0009")


def test_missing_key_refused(app):
    with pytest.raises(ValueError, match="not found"):
        apply_arb_change(app, "nope", "x", "D-0010")


def test_find_by_key_words(app):
    # "onboarding title" should reach the key onboardingTitle even though the text doesn't contain it
    assert "onboardingTitle" in [h["key"] for h in find_text(app, "onboarding title")]


# Week 3 fix A: a wording miss falls back to the distinctive words of the query (golden-set failure R12).
def test_word_fallback_finds_text_from_a_description(app):
    hits = find_text(app, "streak label")
    assert [h["key"] for h in hits] == ["homeStreak"] and hits[0]["match"] == "words"


def test_word_fallback_ignores_generic_ui_words(app):
    assert find_text(app, "leaderboard title") == []  # "title" alone must not match onboardingTitle/settingsTitle


def test_word_fallback_needs_every_distinctive_word(app):
    assert find_text(app, "days in a row") == []  # "row" is nowhere in the app


def test_word_fallback_not_used_when_wording_matches(app):
    assert all(h.get("match") != "words" for h in find_text(app, "Daily reminders"))
