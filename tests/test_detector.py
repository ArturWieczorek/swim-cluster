"""Tests for the direct-probe failure detector (chapter 02).

We drive the detector by hand: call ``tick`` to start a probe, feed it messages
with ``receive``, and move the `FakeClock` forward to make probes time out. No
real sockets, no real waiting.
"""

import pytest

from swimcluster.clock import FakeClock
from swimcluster.detector import FailureDetector
from swimcluster.membership import Address, Member, MemberState
from swimcluster.messages import Ack, Ping
from tests.support import FakeTransport, make_detector, make_membership, state_of

ME: Address = ("10.0.0.1", 7946)
A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)


class TestConfiguration:
    def test_probe_timeout_longer_than_period_is_rejected(self) -> None:
        with pytest.raises(ValueError, match="probe_timeout"):
            FailureDetector(
                ME,
                make_membership(ME, []),
                FakeTransport(),
                FakeClock(),
                period=1.0,
                probe_timeout=2.0,
            )


class TestDirectProbe:
    def test_tick_pings_a_peer(self) -> None:
        transport = FakeTransport()
        membership = make_membership(ME, [A])
        det = make_detector(membership, transport, FakeClock())

        det.tick()

        assert transport.to(A) == [Ping(seq=1, source=ME)]

    def test_tick_does_nothing_when_there_are_no_peers(self) -> None:
        transport = FakeTransport()
        det = make_detector(make_membership(ME, []), transport, FakeClock())

        det.tick()

        assert transport.sent == []

    def test_an_ack_in_time_keeps_the_peer_alive(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, probe_timeout=0.3)

        det.tick()  # seq 1 -> A
        det.receive(Ack(seq=1, source=A))
        clock.advance(0.5)  # past the deadline, but the ack already arrived
        det.check()

        assert state_of(membership, A) == MemberState.ALIVE

    def test_no_ack_before_the_deadline_marks_the_peer_suspect(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, probe_timeout=0.3)

        det.tick()
        clock.advance(0.3)  # reach the deadline with no ack
        det.check()

        assert state_of(membership, A) == MemberState.SUSPECT

    def test_a_stale_ack_for_a_different_probe_is_ignored(self) -> None:
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, probe_timeout=0.3)

        det.tick()  # seq 1
        det.receive(Ack(seq=99, source=A))  # not our probe
        clock.advance(0.3)
        det.check()

        assert state_of(membership, A) == MemberState.SUSPECT

    def test_the_next_tick_resolves_the_previous_probe(self) -> None:
        # tick() calls check() first, so a lost ack is caught at the next period.
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, period=1.0, probe_timeout=0.3)

        det.tick()
        clock.advance(1.0)
        det.tick()  # begins by resolving the timed-out first probe

        assert state_of(membership, A) == MemberState.SUSPECT


class TestAnsweringPings:
    def test_a_ping_is_answered_with_an_ack_to_its_source(self) -> None:
        transport = FakeTransport()
        det = make_detector(make_membership(ME, []), transport, FakeClock())

        det.receive(Ping(seq=7, source=B))

        assert transport.to(B) == [Ack(seq=7, source=ME)]


class TestProbeOrder:
    def test_every_peer_is_probed_once_before_any_repeat(self) -> None:
        transport = FakeTransport()
        membership = make_membership(ME, [A, B])
        det = make_detector(membership, transport, FakeClock(), seed=1)

        det.tick()
        det.tick()
        first_round = {dest for dest, _ in transport.sent}
        assert first_round == {A, B}  # both probed, no repeat within the round

    def test_a_peer_that_left_is_dropped_from_the_queue(self) -> None:
        transport = FakeTransport()
        membership = make_membership(ME, [A, B])
        det = make_detector(membership, transport, FakeClock(), seed=1)

        det.tick()  # probes one of A, B
        # The other peer becomes DEAD before its turn. It was queued to be probed
        # next, but a dead peer must be dropped from the round-robin queue.
        dead_peer = ({A, B} - {transport.sent[0][0]}).pop()
        membership.apply(Member(address=dead_peer, state=MemberState.DEAD, incarnation=1))
        transport.clear()

        det.tick()
        det.tick()
        det.tick()

        assert all(dest != dead_peer for dest, _ in transport.sent)
