from datetime import UTC, datetime

from forkcast.clock import FakeClock, SystemClock


def test_fake_clock_advances():
    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    clock.advance(minutes=15)
    assert clock.now() == datetime(2026, 12, 5, 12, 55, tzinfo=UTC)


def test_fake_clock_set():
    clock = FakeClock(datetime(2026, 12, 5, 12, 40, tzinfo=UTC))
    clock.set(datetime(2026, 12, 6, 8, 0, tzinfo=UTC))
    assert clock.now() == datetime(2026, 12, 6, 8, 0, tzinfo=UTC)


def test_fake_clock_rejects_naive_datetime():
    import pytest

    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 12, 5, 12, 40))


def test_system_clock_is_timezone_aware():
    assert SystemClock().now().tzinfo is not None
