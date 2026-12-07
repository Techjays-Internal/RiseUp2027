from ratelimit import allowed, bucket_for, retry_after


def test_allowed_under_limit():
    assert allowed(99) is True


def test_blocked_at_limit():
    assert allowed(100) is False
    assert allowed(5, limit=5) is False


def test_retry_after():
    assert retry_after(10) == 0
    assert retry_after(100) == 2
    assert retry_after(140) == 60


def test_bucket_for_is_stable():
    assert bucket_for("alice") == bucket_for("alice")
    assert bucket_for("ab") == 3
