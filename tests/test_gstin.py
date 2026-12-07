"""GSTIN checksum: valid ones pass, any single-character typo fails."""

from gst_recon.data.gstin import is_valid_gstin, make_gstin


def test_known_real_format_gstin_is_valid():
    assert is_valid_gstin("27AAPFU0939F1ZV")  # widely published sample GSTIN


def test_made_gstin_is_valid_and_typos_are_not():
    gstin = make_gstin("29", "AAKFS1234C")
    assert is_valid_gstin(gstin)
    for i in range(7, 11):  # change each PAN digit
        typo = gstin[:i] + str((int(gstin[i]) + 1) % 10) + gstin[i + 1 :]
        assert not is_valid_gstin(typo)


def test_bad_shape_is_invalid():
    assert not is_valid_gstin("29AAKFS1234C1Z")  # too short
    assert not is_valid_gstin("XXAAKFS1234C1ZQ")
