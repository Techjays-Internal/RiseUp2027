"""LlmCall: redaction, the text cap, save and read back, and the purge (in-memory SQLite)."""

import datetime as dt
import os

import django
import pytest

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.db import connections  # noqa: E402
from django.utils import timezone  # noqa: E402

from weather.models import LlmCall  # noqa: E402
from weather.usage_models import purge_old_text  # noqa: E402
from weather.usage_redact import MAX_CHARS, clean  # noqa: E402

DB = "usage_test"
EMAIL = "someone" + "@" + "example.com"  # built at run time: no literal address in the repo
SECRETS = ["sk-ant-api03-AbCdEf0123456789xyz", "ghp_AbCdEfGhIjKlMnOpQrStUv0123456789"]
SECRETS += ["github_pat_11ABCDEFG0123456789_abcdefXYZ", "AIzaSyA0123456789abcdefghijklmnop"]
SECRETS += [EMAIL, "+91 98765 43210", "(555) 123-4567", "9876543210"]


@pytest.mark.parametrize("secret", SECRETS)
def test_clean_redacts_secrets_and_contact_details(secret):
    text, truncated = clean(f"before {secret} after")
    assert secret not in text and not truncated
    assert text.startswith("before [REDACTED") and text.endswith("] after")


def test_clean_keeps_the_bearer_word_but_not_the_token():
    assert clean("Bearer abc.DEF-123_xyz")[0] == "Bearer [REDACTED_TOKEN]"


def test_clean_leaves_weather_numbers_and_dates_alone():
    text = "2026-11-18 tmax 31.2 tmin 24.5 rain 0.0 mm, issued 1765500000"
    assert clean(text) == (text, False)


def test_clean_caps_long_text_and_flags_it():
    assert clean("x" * MAX_CHARS) == ("x" * MAX_CHARS, False)
    assert clean("a." * 2_000_000) == ("a." * (MAX_CHARS // 2), True)  # was ~15 s per 40k chars


@pytest.fixture
def db():
    """An in-memory SQLite database holding only the LlmCall table."""
    sqlite = {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:", "OPTIONS": {}}
    connections.settings[DB] = {**connections.settings["default"], **sqlite}
    with connections[DB].schema_editor() as editor:
        editor.create_model(LlmCall)
    yield LlmCall.objects.using(DB)
    connections[DB].close()
    del connections[DB], connections.settings[DB]


def test_row_saves_redacted_and_reads_back(db):
    call = LlmCall(source="healer:developer", model="m", input_tokens=120, output_tokens=30)
    call.prompt, call.payload, call.response = f"mail {EMAIL}", "{}", "y" * (MAX_CHARS + 1)
    call.save(using=DB)
    row = db.get(pk=call.pk)
    assert (row.source, row.input_tokens, row.output_tokens) == ("healer:developer", 120, 30)
    assert (row.prompt, row.payload) == ("mail [REDACTED_EMAIL]", "{}")
    assert len(row.response) == MAX_CHARS and row.truncated


def test_purge_blanks_text_older_than_90_days_and_keeps_counts(db):
    now = timezone.now()
    for age in (91, 89):
        call = LlmCall(source="weather-agent", model="m", input_tokens=5, prompt="p")
        call.payload, call.response = "q", "r"
        call.save(using=DB)
        db.filter(pk=call.pk).update(created_at=now - dt.timedelta(days=age))
    assert purge_old_text(now=now, using=DB) == 1
    old, new = db.order_by("created_at")
    assert (old.prompt, old.payload, old.response, old.input_tokens) == ("", "", "", 5)
    assert (new.prompt, new.payload, new.response) == ("p", "q", "r")
