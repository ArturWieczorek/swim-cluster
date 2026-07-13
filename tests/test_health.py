"""Tests for the health tracker: block-height progress and the stalled flag (ch13)."""

from swimcluster.clock import FakeClock
from swimcluster.health import HealthTracker, NodeMetrics
from swimcluster.membership import Address

A: Address = ("127.0.0.1", 23000)


def reading(
    block: int | None, peers: int | None = 3, mempool: int | None = 0, epoch: int | None = 5
) -> NodeMetrics:
    return NodeMetrics(block_no=block, epoch=epoch, peers=peers, mempool_txs=mempool)


class TestPassingThroughMetrics:
    def test_the_raw_numbers_are_carried_into_the_stats(self) -> None:
        stats = HealthTracker(FakeClock()).observe(A, reading(100, peers=5, mempool=7, epoch=9))
        assert stats.block_no == 100
        assert stats.epoch == 9
        assert stats.peers == 5
        assert stats.mempool_txs == 7


class TestProgress:
    def test_a_first_reading_is_never_stalled(self) -> None:
        assert HealthTracker(FakeClock()).observe(A, reading(100)).stalled is False

    def test_an_advancing_height_is_not_stalled(self) -> None:
        clock = FakeClock()
        tracker = HealthTracker(clock, stall_after=30.0)
        tracker.observe(A, reading(100))
        clock.advance(60.0)  # long gap, but the height moves, so it is fine
        assert tracker.observe(A, reading(101)).stalled is False

    def test_a_frozen_height_becomes_stalled_after_the_threshold(self) -> None:
        clock = FakeClock()
        tracker = HealthTracker(clock, stall_after=30.0)
        tracker.observe(A, reading(100))  # baseline at t=0

        clock.advance(20.0)
        assert tracker.observe(A, reading(100)).stalled is False  # not long enough

        clock.advance(15.0)  # now 35s since the last advance
        assert tracker.observe(A, reading(100)).stalled is True

    def test_a_recovering_height_clears_the_stall(self) -> None:
        clock = FakeClock()
        tracker = HealthTracker(clock, stall_after=10.0)
        tracker.observe(A, reading(100))
        clock.advance(20.0)
        assert tracker.observe(A, reading(100)).stalled is True

        clock.advance(1.0)
        assert tracker.observe(A, reading(101)).stalled is False  # it moved again


class TestMissingMetrics:
    def test_a_missing_block_number_is_not_stalled(self) -> None:
        stats = HealthTracker(FakeClock()).observe(A, reading(None, peers=None, mempool=None))
        assert stats.block_no is None
        assert stats.stalled is False

    def test_forget_rebaselines_a_node(self) -> None:
        clock = FakeClock()
        tracker = HealthTracker(clock, stall_after=10.0)
        tracker.observe(A, reading(100))
        clock.advance(20.0)
        assert tracker.observe(A, reading(100)).stalled is True

        tracker.forget(A)  # node went away and came back
        assert tracker.observe(A, reading(100)).stalled is False  # fresh baseline
