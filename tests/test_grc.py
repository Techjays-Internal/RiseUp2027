from pathlib import Path

from verity.reports.master import render, risk_rating
from verity.agent.loop import RunResult
from verity.agent.tools import EvidenceItem, Finding

COMPANY = {"name": "Acme Dental", "domain": "acme.test", "industry": "healthcare", "employees": 25}


def result(findings, unknowns=(), not_assessed=()):
    return RunResult("run1", findings, list(unknowns), list(not_assessed), [], "Summary.", "finished", 5, 0, 100, 10,
                     1000, Path("traces/run1.jsonl"))


def f(key, sev):
    return Finding(key, sev, [EvidenceItem(source_id="S1", quote="some exact quote")])


def test_rating_is_computed_from_findings_and_stable():
    assert risk_rating([]) == "Low"
    assert risk_rating([f("missing_hsts", "low")]) == "Low"
    assert risk_rating([f("no_dmarc", "medium"), f("no_spf", "medium")]) == "Medium"
    assert risk_rating([f("no_mfa", "high"), f("no_backup_testing", "high")]) == "High"
    assert risk_rating([f("exposed_sensitive_files", "critical")]) == "Critical"
    same = [f("no_mfa", "high"), f("no_dmarc", "medium")]
    assert risk_rating(same) == risk_rating(list(reversed(same)))


def test_master_report_has_every_section_and_never_invents():
    md = render(COMPANY, result([f("no_mfa", "high")], unknowns=["Do you test your backups?"],
                                not_assessed=["web research"]))
    for heading in ("## 1. Executive summary", "## 2. Control areas at a glance", "## 3. Findings and evidence",
                    "## 4. Recommendations and roadmap", "## 5. What was checked", "## 6. Open questions and not assessed",
                    "## 7. NIST CSF 2.0 posture", "## 8. Method and limits", "## Appendix: this run"):
        assert heading in md
    assert '"some exact quote"' in md                         # evidence shown
    assert "**Overall risk: High.**" in md and "Driven by the high-severity finding(s)" in md
    assert "| Identity and access | **Gap proven** (1) |" in md
    assert "| Backup and recovery | Unknown (owner could not say) |" in md   # an unanswered question is not "no gap"
    assert "| Public record | Not assessed |" in md                          # research did not run
    assert "| web research | Not assessed |" in md
    assert "Do you test your backups?" in md                                  # unknowns carried through
    assert "Turn on MFA before tightening email policy" in md                 # order advice only when it applies


def test_master_report_shows_the_question_next_to_an_owner_answer():
    r = result([f("no_mfa", "high")])
    r.questions["S1"] = "Is MFA required for all staff?"
    r.evidence["S1"] = ("ask_owner", "Owner answered: no")
    md = render(COMPANY, r)
    assert 'answering: "Is MFA required for all staff?"' in md
    assert "**Why it matters:**" in md and "## Appendix: evidence collected" in md and "Owner answered: no" in md


def test_clean_report_with_no_findings_says_so():
    md = render(COMPANY, result([]))
    assert "**Overall risk: Low.**" in md and "None proven." in md


def test_every_weakness_has_a_why_it_matters_line():
    from verity.knowledge.taxonomy import WEAKNESSES, WHY
    assert set(WHY) == set(WEAKNESSES)


def test_an_area_nobody_looked_at_is_never_reported_as_fine():
    r = result([f("no_mfa", "high")], unknowns=["Do you test your backups?"])
    r.evidence = {"S1": ("search_documents", "(it-policy.md §1) Backups run nightly."),
                  "S2": ("check_tls", "HTTPS: available")}
    md = render(COMPANY, r)
    assert "| Backup and recovery | Mentioned in documents or owner answers; no finding recorded (not verified, not a conclusion) |" in md
    assert "| Awareness training | **Not covered** (no document or answer mentions it) |" in md
    assert "**Not covered (no document and no owner answer mentions these" in md
    assert "- Awareness training" in md
    assert "| Email authentication | No gap found by the checks |" in md


def test_header_advice_names_only_the_headers_that_are_missing():
    from verity.agent.tools import EvidenceItem, Finding
    from verity.reports.master import describe
    fnd = Finding("missing_security_headers", "low",
                  [EvidenceItem(source_id="S1", quote="Missing: X-Content-Type-Options, Referrer-Policy")])
    title, fix = describe(fnd)
    assert "X-Frame-Options" not in title and "X-Frame-Options" not in fix   # that one is already sent
    assert "X-Content-Type-Options: nosniff" in fix and "Referrer-Policy" in fix


def test_model_summary_is_labelled_as_the_models_own_words():
    md = render(COMPANY, result([f("no_mfa", "high")]))
    assert "written by the model" in md and "> Summary." in md


def test_incomplete_rating_says_why():
    md = render(COMPANY, result([], unknowns=["a?", "b?", "c?", "d?"]))
    assert "**Overall risk: Incomplete.**" in md and "not called low risk" in md


def test_header_advice_ignores_the_present_line_in_a_longer_quote():
    from verity.agent.tools import EvidenceItem, Finding
    from verity.reports.master import describe
    quote = "Present: Strict-Transport-Security, X-Frame-Options Missing: X-Content-Type-Options, Referrer-Policy"
    title, fix = describe(Finding("missing_security_headers", "low", [EvidenceItem(source_id="S1", quote=quote)]))
    assert "X-Frame-Options" not in title and "X-Frame-Options" not in fix


def test_an_owner_answer_counts_as_a_mention_only_for_the_question_it_answered():
    r = result([], unknowns=[])
    r.evidence = {"S1": ("ask_owner", "Owner answered: no")}
    r.questions = {"S1": "Do you test your backups by restoring?"}
    md = render(COMPANY, r)
    assert "| Backup and recovery | Mentioned in documents or owner answers" in md
    assert "| Patching | **Not covered**" in md          # the same "no" says nothing about patching
