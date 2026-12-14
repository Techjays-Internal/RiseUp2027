import json

from tests.test_env import CASE
from verity.sources.env import FixtureEnv
from verity.agent.tools import Toolbox

RESEARCH_CASE = {
    **CASE,
    "research": [
        {"title": "Acme Dental notifies patients of data breach", "url": "https://news.example/acme-breach",
         "snippet": "Acme Dental said attackers accessed patient records in a 2025 data breach."},
        {"title": "Acme Dental opens new clinic", "url": "https://news.example/acme-clinic",
         "snippet": "The practice opened a second location downtown."},
    ],
    "checks": {**CASE["checks"], "exposure": {"/.env": 200, "/.git/HEAD": 404}},
    "documents": CASE["documents"] + [{"name": "vendors.md",
                                       "text": "We do not review the security of our software vendors or suppliers."}],
}


def call(box, name, **args):
    return box.call(name, json.dumps(args))


def test_research_returns_cited_results():
    box = Toolbox(FixtureEnv(RESEARCH_CASE))
    out = call(box, "research_company", query="Acme Dental data breach")
    assert out.startswith("[S1]") and "https://news.example/acme-breach" in out
    ok = call(box, "record_finding", weakness="past_breach_reported",
              evidence=[{"source_id": "S1", "quote": "attackers accessed patient records"}])
    assert ok.startswith("OK")


def test_research_not_configured_is_not_assessed():
    box = Toolbox(FixtureEnv(CASE))  # no research block
    out = call(box, "research_company", query="Acme breach")
    assert out.startswith("NOT ASSESSED") and "web research" in box.not_assessed


def test_active_check_requires_owner_confirmation():
    box = Toolbox(FixtureEnv(RESEARCH_CASE))  # owner_confirms_ownership missing -> no
    out = call(box, "run_exposure_check", domain="acme.test")
    assert out.startswith("NOT RUN") and box.not_assessed == ["exposed files check (owner did not confirm)"]


def test_active_check_runs_after_confirmation():
    box = Toolbox(FixtureEnv({**RESEARCH_CASE, "owner_confirms_ownership": True}))
    out = call(box, "run_exposure_check", domain="acme.test")
    assert "/.env: publicly accessible" in out
    assert call(box, "record_finding", weakness="exposed_sensitive_files",
                evidence=[{"source_id": "S1", "quote": "/.env: publicly accessible"}]).startswith("OK")


def test_vendor_policy_gap_is_findable():
    box = Toolbox(FixtureEnv(RESEARCH_CASE))
    out = call(box, "search_documents", query="vendor supplier security review")
    assert "do not review the security of our software vendors" in out


def test_web_text_cannot_prove_internal_controls_and_severity_is_fixed():
    case = {**RESEARCH_CASE, "research": RESEARCH_CASE["research"] + [
        {"title": "Acme Dental IT review", "url": "https://blog.example/acme",
         "snippet": "Acme Dental staff do not use MFA on email accounts."}]}
    box = Toolbox(FixtureEnv(case))
    call(box, "research_company", query="Acme Dental MFA email")
    box.ledger.turn = 1
    out = call(box, "record_finding", weakness="no_mfa",
               evidence=[{"source_id": "S1", "quote": "do not use MFA on email accounts"}])
    assert out.startswith("REJECTED") and not box.findings
    out = call(box, "record_finding", weakness="no_mfa", severity="low",
               evidence=[{"source_id": "S1", "quote": "do not use MFA on email accounts"}])
    assert out.startswith("REJECTED")  # extra severity field is ignored, gate still applies


def test_exposure_needs_real_file_content():
    from verity.sources.passive import EXPOSURE_PATHS
    env, head = EXPOSURE_PATHS["/.env"], EXPOSURE_PATHS["/.git/HEAD"]
    assert env("DB_PASSWORD=hunter2\n") and env("# config\nAPI_KEY=x")
    assert not env("<!doctype html><a href='?x=1'>") and not env("Not found")
    assert head("ref: refs/heads/main\n") and not head("<html>ref:")


def test_web_text_cannot_withdraw_a_finding():
    case = {**RESEARCH_CASE, "research": [{"title": "Acme Dental", "url": "https://x.example/a",
                                           "snippet": "Acme Dental staff all use MFA on email accounts."}]}
    box = Toolbox(FixtureEnv(case))
    box.findings.append(__import__("verity.agent.tools", fromlist=["Finding"]).Finding("no_mfa", "high", []))
    call(box, "research_company", query="Acme Dental MFA email")
    box.ledger.turn = 1
    out = call(box, "withdraw_finding", weakness="no_mfa", reason="web says MFA used",
               evidence=[{"source_id": "S1", "quote": "all use MFA on email accounts"}])
    assert out.startswith("REJECTED") and box.findings


def test_web_results_not_about_the_company_are_dropped():
    case = {**RESEARCH_CASE, "research": [
        {"title": "Massive data breach exposes 184M logins", "url": "https://news.example/generic",
         "snippet": "Attackers leaked passwords from many platforms."},
        {"title": "Acme Dental notifies patients", "url": "https://news.example/acme",
         "snippet": "Acme Dental said attackers accessed patient records."}]}
    box = Toolbox(FixtureEnv(case))
    out = call(box, "research_company", query="Acme Dental attackers leaked passwords")
    assert "184M" not in out and "Acme Dental said" in out and "1 result(s) dropped" in out
    assert box.sources == ["https://news.example/acme"]


def test_breach_database_supports_reported_breach_only():
    box = Toolbox(FixtureEnv({**CASE, "breaches": [{"title": "Acme", "date": "2024-01-02", "count": 5000,
                                                   "data": ["Email addresses", "Passwords"]}]}))
    out = call(box, "check_breach_database", domain="acme.test")
    assert "Acme breach on 2024-01-02 (the site's user accounts), 5,000 accounts" in out
    box.ledger.turn = 1
    assert call(box, "record_finding", weakness="past_breach_reported",
                evidence=[{"source_id": "S1", "quote": "Acme breach on 2024-01-02"}]).startswith("OK")
    assert call(box, "record_finding", weakness="no_mfa",
                evidence=[{"source_id": "S1", "quote": "Acme breach on 2024-01-02"}]).startswith("REJECTED")


def test_rating_says_incomplete_when_we_could_not_look():
    from verity.reports.master import risk_rating
    assert risk_rating([], ["q1", "q2", "q3"], ["web research"]) == "Incomplete"
    assert risk_rating([], ["q1"], []) == "Low"


def test_version_disclosure_needs_a_version_number():
    from verity.sources.passive import format_headers
    out = format_headers({"status": 200, "present": [], "missing": [], "disclosed": ["Server: nginx/1.18.0"]})
    assert "Software version disclosed: Server: nginx/1.18.0" in out


def test_about_company_uses_host_and_whole_words_only():
    from verity.agent.tools import about_company
    co = {"name": "Techjays", "domain": "techjays.com"}
    assert about_company({"url": "https://blog.techjays.com/x", "title": "", "snippet": ""}, co)
    assert about_company({"url": "https://news.example/a", "title": "Techjays raises funding", "snippet": ""}, co)
    assert not about_company({"url": "https://evil.example/techjays-breach", "title": "Huge leak", "snippet": ""}, co)
    assert not about_company({"url": "https://techjays.com.evil.example/", "title": "", "snippet": ""}, co)
    assert not about_company({"url": "https://x.example", "title": "notechjaysfan", "snippet": ""}, co)


def test_quote_must_show_the_fault_not_just_exist():
    from verity.agent.evidence import EvidenceLedger
    from verity.agent.tools import PROOF
    import re
    led = EvidenceLedger()
    sid = led.add("check_email_security", "SPF record: v=spf1 -all\nDMARC record: v=DMARC1; p=quarantine\nDMARC policy: p=quarantine")
    lines = led.lines_with(sid, "DMARC policy: p=quarantine")
    assert not any(re.search(PROOF["weak_dmarc"], ln) for ln in lines)
    sid2 = led.add("check_http_headers", "Status: 200\nPresent: X-Frame-Options\nMissing: Strict-Transport-Security")
    assert not any(re.search(PROOF["missing_security_headers"], ln) for ln in led.lines_with(sid2, "Present: X-Frame-Options"))
    assert any(re.search(PROOF["missing_hsts"], ln) for ln in led.lines_with(sid2, "Missing: Strict-Transport-Security"))
    assert re.search(PROOF["tls_outdated_protocol"], "Protocol: TLSv1.1") and not re.search(PROOF["tls_outdated_protocol"], "Protocol: TLSv1.3")
    assert re.search(PROOF["tls_expired"], "Certificate expires in: 9 days") and not re.search(PROOF["tls_expired"], "Certificate expires in: 90 days")


def test_deep_research_passages_are_evidence_for_reported_weaknesses_only():
    box = Toolbox(FixtureEnv(RESEARCH_CASE))
    out = call(box, "deep_research", domain=RESEARCH_CASE["company"]["domain"])
    assert out.startswith("[S1]") and "https://news.example/acme-breach" in out and "read" in out
    bad = call(box, "record_finding", weakness="no_mfa", evidence=[{"source_id": "S1", "quote": "attackers accessed patient records"}])
    assert bad.startswith("REJECTED")
    ok = call(box, "record_finding", weakness="past_breach_reported",
              evidence=[{"source_id": "S1", "quote": "attackers accessed patient records"}])
    assert ok.startswith("OK")


def test_deep_research_keeps_only_verbatim_passages(monkeypatch):
    from verity.sources import deep_research as dr
    page = {"url": "https://acme.example/security", "title": "Security", "content": "Acme is SOC 2 Type II certified since 2023.\nWe love cats."}
    monkeypatch.setattr(dr, "_json_call", lambda s, u: {"passages": [
        {"quote": "Acme is SOC 2 Type II certified since 2023.", "topic": "certification"},
        {"quote": "Acme is fully ISO 27001 certified and very secure.", "topic": "certification"}]})
    kept, dropped = dr.extract({"name": "Acme", "domain": "acme.example"}, page)
    assert [p.quote for p in kept] == ["Acme is SOC 2 Type II certified since 2023."] and dropped == 1


def test_page_reader_refuses_local_addresses():
    from verity.sources.research import read_page
    assert read_page("http://127.0.0.1:8000/") is None


def test_pinned_connection_refuses_private_addresses():
    import pytest
    from verity.sources.research import _pinned_address
    with pytest.raises(OSError):
        _pinned_address("localhost", 80)
