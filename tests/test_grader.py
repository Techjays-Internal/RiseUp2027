from evals.run_evals import grade


def test_grade_pass_fail_and_optional():
    case = {"expected": ["no_dmarc", "no_mfa"], "optional": ["missing_csp"]}
    assert grade(case, ["no_dmarc", "no_mfa", "missing_csp"])["passed"]
    g = grade(case, ["no_dmarc"])
    assert not g["passed"] and g["recall"] == 0.5 and g["missed"] == ["no_mfa"]
    g = grade(case, ["no_dmarc", "no_mfa", "no_spf"])
    assert not g["passed"] and g["false_positives"] == ["no_spf"]


def test_clean_control_passes_only_when_nothing_found():
    assert grade({"expected": []}, [])["passed"]
    assert not grade({"expected": []}, ["no_mfa"])["passed"]
