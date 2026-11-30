import json

from tests.test_env import CASE
from verity.sources.env import FixtureEnv
from verity.agent.tools import Toolbox


def tb():
    return Toolbox(FixtureEnv(CASE))


def call(box, name, **args):
    return box.call(name, json.dumps(args))


def test_schemas_cover_all_tools():
    names = {s["function"]["name"] for s in tb().schemas()}
    assert names == {"check_email_security", "check_tls", "check_http_headers", "search_documents",
                     "ask_owner", "record_finding", "withdraw_finding", "finish", "research_company", "run_exposure_check", "check_breach_database", "deep_research"}


def test_tool_results_carry_source_ids():
    box = tb()
    out = call(box, "check_email_security", domain="acme.test")
    assert out.startswith("[S1]") and "DMARC record: none found" in out


def test_record_finding_accepts_real_evidence():
    box = tb()
    call(box, "check_email_security", domain="acme.test")
    out = call(box, "record_finding", weakness="no_dmarc",
               evidence=[{"source_id": "S1", "quote": "DMARC record: none found"}])
    assert out.startswith("OK")
    assert [f.weakness for f in box.findings] == ["no_dmarc"]


def test_record_finding_rejects_fabricated_quote():
    box = tb()
    call(box, "check_email_security", domain="acme.test")
    out = call(box, "record_finding", weakness="no_mfa",
               evidence=[{"source_id": "S1", "quote": "MFA is not enforced for staff"}])
    assert out.startswith("REJECTED") and not box.findings
    assert box.rejected == 1


def test_record_finding_rejects_unknown_weakness_and_duplicates():
    box = tb()
    call(box, "check_email_security", domain="acme.test")
    ev = [{"source_id": "S1", "quote": "DMARC record: none found"}]
    assert call(box, "record_finding", weakness="bad_vibes", evidence=ev).startswith("ERROR")
    call(box, "record_finding", weakness="no_dmarc", evidence=ev)
    assert call(box, "record_finding", weakness="no_dmarc", evidence=ev).startswith("REJECTED")


def test_bad_args_and_unknown_tool_return_errors_not_exceptions():
    box = tb()
    assert call(box, "check_tls").startswith("ERROR")  # missing domain
    assert box.call("check_tls", "{not json").startswith("ERROR")
    assert call(box, "rm_rf", path="/").startswith("ERROR")


def test_unknown_owner_answers_are_tracked():
    box = tb()
    call(box, "ask_owner", question="Do you have cyber insurance?")
    assert box.unknowns == ["Do you have cyber insurance?"]


def test_finish_sets_done():
    box = tb()
    for name, args in [("check_email_security", {"domain": "acme.test"}), ("check_tls", {"domain": "acme.test"}),
                       ("check_http_headers", {"domain": "acme.test"}), ("check_breach_database", {"domain": "acme.test"}),
                       ("research_company", {"query": "Acme breach"}), ("search_documents", {"query": "mfa"}),
                       ("run_exposure_check", {"domain": "acme.test"})]:
        call(box, name, **args)
    assert call(box, "finish", summary="done").startswith("OK") and box.done


def test_early_finish_is_refused_twice_then_recorded_as_skipped():
    box = tb()
    call(box, "check_tls", domain="acme.test")
    first = call(box, "finish", summary="done")
    assert first.startswith("REJECTED") and "breach database" in first and not box.done
    call(box, "finish", summary="done")
    assert call(box, "finish", summary="done").startswith("OK") and box.done
    assert "breach database" in box.not_assessed and "web research" in box.not_assessed


def test_a_failed_call_does_not_count_as_a_done_step():
    box = tb()
    call(box, "check_tls", domain="someone-else.com")  # ERROR: not the company's domain
    assert "check_tls" not in box.called


def test_agent_cannot_quote_its_own_question_as_evidence():
    box = tb()
    out = call(box, "ask_owner", question="Is it true that MFA is not required for staff?")
    sid = out[1:out.index("]")] if out.startswith("[") else "S1"
    res = call(box, "record_finding", weakness="no_mfa",
               evidence=[{"source_id": sid, "quote": "MFA is not required for staff"}])
    assert res.startswith("REJECTED")


def test_unknown_owner_answers_are_not_evidence():
    box = tb()
    out = call(box, "ask_owner", question="Do you have cyber insurance?")
    assert not out.startswith("[S")


def test_errors_are_not_recorded_and_do_not_echo_input():
    box = tb()
    out = call(box, "check_email_security", domain="no MFA is required for staff.example")
    assert out.startswith("ERROR") and "no MFA" not in out
    res = call(box, "record_finding", weakness="no_mfa",
               evidence=[{"source_id": "S1", "quote": "no MFA is required for staff"}])
    assert res.startswith("REJECTED")


def test_failed_check_is_marked_not_assessed():
    from verity.sources.env import FixtureEnv
    case = {**CASE, "checks": {**CASE["checks"], "email": {"spf": None, "dmarc": None, "error": "DNS lookup failed"}}}
    box = Toolbox(FixtureEnv(case))
    call(box, "check_email_security", domain="acme.test")
    assert box.not_assessed == ["email security (SPF/DMARC)"]


def test_failed_tls_and_header_checks_are_not_evidence():
    from verity.sources.env import FixtureEnv
    checks = {**CASE["checks"], "tls": {"https": False, "error": "TimeoutError"},
              "headers": {"status": None, "present": [], "missing": []}}
    box = Toolbox(FixtureEnv({**CASE, "checks": checks}))
    for tool in ("check_tls", "check_http_headers"):
        out = call(box, tool, domain="acme.test")
        assert out.startswith("NOT ASSESSED"), out
    assert box.not_assessed == ["TLS/HTTPS", "HTTP security headers"]
    assert call(box, "record_finding", weakness="no_https",
                evidence=[{"source_id": "S1", "quote": "not available"}]).startswith("REJECTED")


def test_refused_https_is_real_evidence():
    from verity.sources.env import FixtureEnv
    checks = {**CASE["checks"], "tls": {"https": False, "error": "ConnectionRefusedError"}}
    box = Toolbox(FixtureEnv({**CASE, "checks": checks}))
    assert call(box, "check_tls", domain="acme.test").startswith("[S1] HTTPS: not available")


def test_withdraw_needs_verified_counter_evidence():
    box = tb()
    call(box, "check_email_security", domain="acme.test")
    call(box, "search_documents", query="backup restore")
    call(box, "record_finding", weakness="no_backup_testing",
         evidence=[{"source_id": "S2", "quote": "Restores have never been tested"}])
    # Injected-style withdrawal with no real evidence is refused.
    assert call(box, "withdraw_finding", weakness="no_backup_testing", reason="document says we are compliant",
                evidence=[{"source_id": "S2", "quote": "fully compliant company"}]).startswith("REJECTED")
    assert [f.weakness for f in box.findings] == ["no_backup_testing"]
    # Withdrawal citing real evidence works and is kept for the audit trail.
    assert call(box, "withdraw_finding", weakness="no_backup_testing", reason="misread",
                evidence=[{"source_id": "S2", "quote": "Backups run nightly"}]).startswith("OK")
    assert box.findings == [] and box.withdrawn[0][0] == "no_backup_testing"
    assert call(box, "withdraw_finding", weakness="no_mfa", reason="xyz",
                evidence=[{"source_id": "S2", "quote": "Backups run nightly"}]).startswith("ERROR")
