from tests.test_loop import script
from tests.test_env import CASE
from verity.sources.env import FixtureEnv
from verity.agent.loop import run_assessment
from verity.reports.master import render


def test_report_lists_findings_with_evidence_unknowns_and_fixes(tmp_path):
    result = run_assessment(FixtureEnv(CASE), script(), trace_dir=tmp_path)
    md = render(CASE["company"], result)
    assert md.startswith("# Security assessment: Acme Dental")
    assert "No restore-tested backups" in md or "Backups are not restore-tested" in md
    assert '"Restores have never been tested"' in md  # the quoted evidence
    assert "## 4. Recommendations and roadmap" in md
    assert "findings the evidence gate rejected: 1" in md
