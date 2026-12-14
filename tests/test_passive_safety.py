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


def test_retry_tries_again_after_a_transient_error_and_gives_up_at_once_on_a_real_answer():
    from verity.sources.passive import retry
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 2:
            raise TimeoutError
        return "ok"

    assert retry(flaky, wait=0) == "ok" and len(calls) == 2
    refused = []

    def refuse():
        refused.append(1)
        raise ConnectionRefusedError

    try:
        retry(refuse, wait=0, give_up_on=(ConnectionRefusedError,))
    except ConnectionRefusedError:
        pass
    assert len(refused) == 1  # a real answer is not retried
    always = []

    def down():
        always.append(1)
        raise TimeoutError

    try:
        retry(down, tries=3, wait=0)
    except TimeoutError:
        pass
    assert len(always) == 3


def test_retry_does_not_repeat_a_wrapped_real_answer():
    import ssl
    import urllib.error
    from verity.sources.passive import REAL_ANSWERS, retry
    for real in (urllib.error.URLError(ConnectionRefusedError()), urllib.error.URLError(ssl.SSLCertVerificationError()),
                 ssl.SSLError("handshake failure")):
        calls = []

        def fn(real=real):
            calls.append(1)
            raise real

        try:
            retry(fn, wait=0, give_up_on=REAL_ANSWERS)
        except Exception:
            pass
        assert len(calls) == 1
