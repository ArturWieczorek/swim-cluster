"""Tests for the injectable clocks."""

import pytest

from swimcluster.clock import FakeClock, MonotonicClock


class TestFakeClock:
    def test_starts_at_zero_by_default(self) -> None:
        assert FakeClock().now() == 0.0

    def test_can_start_at_a_given_time(self) -> None:
        assert FakeClock(start=100.0).now() == 100.0

    def test_advance_moves_time_forward(self) -> None:
        c = FakeClock()
        c.advance(2.5)
        c.advance(0.5)
        assert c.now() == 3.0

    def test_advance_cannot_go_backwards(self) -> None:
        with pytest.raises(ValueError, match="forward"):
            FakeClock().advance(-1.0)


class TestMonotonicClock:
    def test_never_goes_backwards(self) -> None:
        c = MonotonicClock()
        first = c.now()
        second = c.now()
        assert second >= first
