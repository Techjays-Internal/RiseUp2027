from medbuddy.tools import check_interactions, find_generic, find_medicine


def test_exact_and_alias_names_resolve():
    assert find_medicine("Telma 40")["salt"] == "telmisartan"
    assert find_medicine("telma40")["brand"] == "Telma 40"
    assert find_medicine("ecospirin")["brand"] == "Ecosprin 75"


def test_wrong_strength_is_not_silently_matched():
    result = find_medicine("Telma 400")
    assert result["found"] is False
    assert "Telma 40" in result["suggestions"]


def test_unknown_medicine_is_reported_not_guessed():
    assert find_medicine("Zyxolin 20")["found"] is False


def test_monthly_cost_uses_tablets_per_day():
    assert find_medicine("Glycomet 500", tablets_per_day=2)["brand_monthly_inr"] == 90


def test_generic_needs_matching_form():
    sr = find_generic("metformin", "500 mg", "sustained-release tablet")
    plain = find_generic("metformin", "500 mg", "tablet")
    assert sr["code"] != plain["code"]
    assert find_generic("aspirin", "75 mg", "capsule")["found"] is False


def test_combination_generic():
    result = find_generic("telmisartan + hydrochlorothiazide", "40 mg + 12.5 mg", "tablet")
    assert result["code"] == "JA-0102"


def test_missing_generic():
    assert find_generic("montelukast", "10 mg", "tablet")["found"] is False


def test_interactions_split_combination_salts():
    found = check_interactions(["ibuprofen + paracetamol", "aspirin"])["interactions"]
    assert [(sorted(i["salts"]), i["severity"]) for i in found] == [(["aspirin", "ibuprofen"], "major")]


def test_no_interactions_for_safe_list():
    assert check_interactions(["amlodipine", "atorvastatin", "pantoprazole"])["interactions"] == []


def test_mismatched_salt_and_strength_returns_a_hint():
    result = find_generic("telmisartan + hydrochlorothiazide", "40 mg", "tablet")
    assert result["found"] is False and "hint" in result


def test_close_typo_with_same_numbers_resolves():
    assert find_medicine("Combiflame")["brand"] == "Combiflam"
    assert find_medicine("glycomet 500 sr")["form"] == "sustained-release tablet"


def test_single_salt_has_no_pairs_to_check():
    result = check_interactions(["telmisartan"])
    assert result["interactions"] == [] and "note" in result


def test_interaction_check_ignores_case_and_order():
    found = check_interactions(["IBUPROFEN", "Warfarin"])["interactions"]
    assert [i["severity"] for i in found] == ["major"]


def test_same_salt_in_two_medicines_is_flagged():
    found = check_interactions(["ibuprofen", "ibuprofen + paracetamol"])["interactions"]
    assert {"salts": ["ibuprofen", "ibuprofen"], "severity": "major"}.items() <= found[0].items()


def test_generic_name_is_matched_without_a_brand_price():
    plain = find_medicine("metformin 500", tablets_per_day=2)
    assert (plain["salt"], plain["form"], plain["brand"], plain["brand_monthly_inr"]) == \
        ("metformin", "tablet", None, None)
    assert find_medicine("metformin 500 SR")["form"] == "sustained-release tablet"
    assert find_medicine("paracetamol 650")["salt"] == "paracetamol"


def test_generic_name_with_wrong_strength_is_not_matched():
    assert find_medicine("metformin 850")["found"] is False
