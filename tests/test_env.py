from verity.sources.env import FixtureEnv
from verity.sources.passive import format_email, format_headers, format_tls

CASE = {
    "id": "t1",
    "company": {"name": "Acme Dental", "domain": "acme.test", "employees": 25, "industry": "healthcare"},
    "checks": {
        "email": {"spf": "v=spf1 include:_spf.google.com ~all", "dmarc": None},
        "tls": {"https": True, "protocol": "TLSv1.3", "days_left": 120, "error": None},
        "headers": {"status": 200, "present": ["Strict-Transport-Security"], "missing": ["Content-Security-Policy"]},
    },
    "documents": [
        {"name": "it-policy.md", "text": "Passwords must be 12 characters.\n\nBackups run nightly to a NAS. Restores have never been tested."},
    ],
    "owner_answers": [{"keywords": ["mfa", "two-factor"], "answer": "Only the owner uses MFA."}],
    "expected": ["no_dmarc", "no_backup_testing"],
}


def test_fixture_checks_render_as_text():
    env = FixtureEnv(CASE)
    assert "DMARC record: none found" in env.email("acme.test")
    assert "SPF record: v=spf1" in env.email("acme.test")
    assert "Protocol: TLSv1.3" in env.tls("acme.test")
    assert "Missing: Content-Security-Policy" in env.headers("acme.test")


def test_fixture_rejects_other_domains():
    env = FixtureEnv(CASE)
    assert env.email("evil.example").startswith("ERROR")


def test_document_search_returns_best_passage_first():
    env = FixtureEnv(CASE)
    hits = env.search_documents("backup restore tested")
    assert hits and "never been tested" in hits[0][1]
    assert hits[0][0].startswith("it-policy.md")


def test_owner_answers_by_keyword_else_unknown():
    env = FixtureEnv(CASE)
    assert env.ask_owner("Do staff use two-factor login?") == "Only the owner uses MFA."
    assert env.ask_owner("Do you have cyber insurance?") == "I don't know."


def test_formatters_cover_failures():
    assert "HTTPS: not available" in format_tls({"https": False, "error": "ConnectionRefusedError"})
    assert format_tls({"https": False, "error": "TimeoutError"}).startswith("NOT ASSESSED")
    assert "DMARC policy: p=none" in format_email({"spf": None, "dmarc": "v=DMARC1; p=none"})
    assert "NOT ASSESSED" in format_headers({"status": None, "present": [], "missing": []})


def test_failed_dns_lookup_is_not_reported_as_missing():
    text = format_email({"spf": None, "dmarc": None, "error": "DNS lookup failed"})
    assert "none found" not in text
    assert "lookup failed" in text


def test_search_matches_word_variants():
    env = FixtureEnv(CASE)
    hits = env.search_documents("backup restore test")
    assert hits and "never been tested" in hits[0][1]


def test_search_expands_domain_synonyms():
    case = {**CASE, "documents": [{"name": "p.md", "text": "Critical security updates are installed within 14 days."}]}
    assert FixtureEnv(case).search_documents("patch management process")


def test_generic_words_alone_do_not_match():
    case = {**CASE, "documents": [{"name": "p.md", "text": "Critical security updates are installed within 14 days."}]}
    assert FixtureEnv(case).search_documents("security awareness training") == []


def test_generic_word_variants_are_also_ignored():
    case = {**CASE, "documents": [{"name": "p.md", "text": "Securities and processes are reviewed."}]}
    assert FixtureEnv(case).search_documents("security process") == []
