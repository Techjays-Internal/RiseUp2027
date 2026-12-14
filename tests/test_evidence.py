from verity.agent.evidence import EvidenceLedger
from verity.knowledge.taxonomy import WEAKNESSES


def test_quote_must_appear_in_a_recorded_source():
    ledger = EvidenceLedger()
    sid = ledger.add("check_email_security", "DMARC record: none found for acme.test")
    assert ledger.verify(sid, "DMARC record: none found")
    assert not ledger.verify(sid, "DMARC policy is p=reject")  # fabricated quote
    assert not ledger.verify("S99", "anything")  # unknown source


def test_quote_match_ignores_whitespace_and_case():
    ledger = EvidenceLedger()
    sid = ledger.add("search_documents", "Backups are taken nightly.\n  They are never   tested.")
    assert ledger.verify(sid, "they are never tested")


def test_short_quotes_are_rejected():
    ledger = EvidenceLedger()
    sid = ledger.add("x", "no MFA is required")
    assert not ledger.verify(sid, "no")  # too short to be evidence


def test_taxonomy_entries_have_severity_and_csf():
    assert "no_dmarc" in WEAKNESSES
    for key, w in WEAKNESSES.items():
        assert w.severity in {"low", "medium", "high", "critical"}, key
        assert w.csf.startswith(("GV.", "ID.", "PR.", "DE.", "RS.", "RC.")), key


def test_quote_must_align_to_word_boundaries():
    ledger = EvidenceLedger()
    sid = ledger.add("x", "Restores are untested by policy")
    assert not ledger.verify(sid, "tested by policy")  # cut from inside 'untested'
    assert ledger.verify(sid, "untested by policy")


def test_quote_needs_two_words():
    ledger = EvidenceLedger()
    sid = ledger.add("x", "Status: unreachable-everywhere-always")
    assert not ledger.verify(sid, "unreachable-everywhere")
