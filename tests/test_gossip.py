"""Tests for the gossip buffer (chapter 05).

The buffer holds updates waiting to be spread. We check that it keeps only the
freshest update per member, spreads least-spread updates first, respects the
per-message limit, and drops an update once it has been spread enough times.
"""

from swimcluster.gossip import Gossip
from swimcluster.membership import Address, Member, MemberState

A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)
C: Address = ("10.0.0.4", 7946)


def alive(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.ALIVE, incarnation=inc)


def suspect(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.SUSPECT, incarnation=inc)


class TestBuffering:
    def test_an_added_update_is_handed_out(self) -> None:
        g = Gossip()
        g.add(alive(A, 0))
        assert g.take(cluster_size=4, limit=10) == [alive(A, 0)]

    def test_only_the_freshest_update_per_member_is_kept(self) -> None:
        g = Gossip()
        g.add(alive(A, 0))
        g.add(suspect(A, 3))  # newer, replaces
        assert g.pending() == 1
        assert g.take(cluster_size=4, limit=10) == [suspect(A, 3)]

    def test_stale_updates_are_dropped_on_arrival(self) -> None:
        g = Gossip()
        g.add(suspect(A, 3))
        g.add(alive(A, 1))  # older than what we hold, ignored
        assert g.take(cluster_size=4, limit=10) == [suspect(A, 3)]

    def test_the_limit_caps_updates_per_message(self) -> None:
        g = Gossip()
        g.add(alive(A, 0))
        g.add(alive(B, 0))
        g.add(alive(C, 0))
        assert len(g.take(cluster_size=4, limit=2)) == 2


class TestSpreadingAndForgetting:
    def test_least_spread_updates_go_first(self) -> None:
        g = Gossip(multiplier=10)  # high bound so nothing is dropped here
        g.add(alive(A, 0))
        g.take(cluster_size=4, limit=10)  # A spread once
        g.add(alive(B, 0))  # B has never been spread

        # B (0 transmits) should be preferred over A (1 transmit).
        assert g.take(cluster_size=4, limit=1) == [alive(B, 0)]

    def test_an_update_is_forgotten_after_enough_transmissions(self) -> None:
        # cluster_size 1 -> ceil(log2(2)) = 1, multiplier 2 -> bound of 2 sends.
        g = Gossip(multiplier=2)
        g.add(alive(A, 0))

        assert g.take(cluster_size=1, limit=10) == [alive(A, 0)]  # send 1
        assert g.take(cluster_size=1, limit=10) == [alive(A, 0)]  # send 2, hits bound
        assert g.pending() == 0
        assert g.take(cluster_size=1, limit=10) == []  # gone

    def test_a_bigger_cluster_gets_more_transmissions(self) -> None:
        g = Gossip(multiplier=1)
        g.add(alive(A, 0))
        # cluster_size 7 -> ceil(log2(8)) = 3 sends before being forgotten.
        for _ in range(3):
            assert g.take(cluster_size=7, limit=10) == [alive(A, 0)]
        assert g.pending() == 0
