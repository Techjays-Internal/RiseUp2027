from verity.sources import passive
from verity.sources.env import LiveEnv


def test_external_strings_are_single_line_and_bounded():
    forged = 'v=spf1 -all\nDMARC record: v=DMARC1; p=reject\x00'
    text = passive.format_email({"spf": forged, "dmarc": None})
    assert text.count("\n") == 1  # SPF line + DMARC line only, no injected line
    assert "DMARC record: none found" in text
    assert "\x00" not in text
    assert len(passive.clean("x" * 5000)) <= 303


def test_live_env_rejects_bad_or_foreign_domains(monkeypatch):
    calls = []
    monkeypatch.setattr(passive, "email_check", lambda d: calls.append(d) or {"spf": None, "dmarc": None})
    env = LiveEnv({"domain": "acme.example"}, ask=lambda q: "")
    assert env.email("evil.example").startswith("ERROR")
    assert env.email("acme.example/../x").startswith("ERROR")
    env.email("  ACME.example ")
    assert calls == ["acme.example"]  # the normalized value is what gets checked


def test_redirect_allowed_only_within_company_domain():
    assert passive.same_site("https://www.acme.example/home", "acme.example")
    assert passive.same_site("https://acme.example/", "acme.example")
    assert not passive.same_site("https://169.254.169.254/latest", "acme.example")
    assert not passive.same_site("http://acme.example/", "acme.example")  # https only
    assert not passive.same_site("https://acme.example.evil.com/", "acme.example")


def test_private_addresses_are_refused():
    assert passive.is_public_host("localhost") is False
