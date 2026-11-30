import re

from forkcast.ids import new_user_id, user_ref, valid_user_id


def test_new_ids_are_random_and_well_formed():
    a, b = new_user_id(), new_user_id()
    assert re.fullmatch(r"u-[0-9a-f]{24}", a)
    assert a != b
    assert valid_user_id(a)


def test_only_issued_ids_are_valid():
    for bad in [
        "demo-user",
        "asha",
        "u-",
        "u-123",
        "u-" + "g" * 24,
        "U-" + "0" * 24,
        "u-" + "0" * 25,
        None,
        7,
    ]:
        assert not valid_user_id(bad), bad


def test_user_ref_is_a_short_stable_fingerprint():
    user = new_user_id()
    assert re.fullmatch(r"[0-9a-f]{8}", user_ref(user))
    assert user_ref(user) == user_ref(user)
    assert user_ref(user) != user_ref(new_user_id())
