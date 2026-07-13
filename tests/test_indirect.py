"""Tests for indirect probes, the ping-req mechanism (chapter 03).

The scenario throughout: ME probes a target, the direct ping goes unanswered, and
ME falls back to asking other peers for help. We check that help is requested,
that a relayed ack rescues the target, and that only a total failure suspects it.
We also test the relay role: what a node does when *it* is asked to help.
"""

from swimcluster.clock import FakeClock
from swimcluster.detector import FailureDetector
from swimcluster.membership import Address, MemberState
from swimcluster.messages import Ack, Ping, PingReq
from tests.support import FakeTransport, make_detector, make_membership, state_of

ME: Address = ("10.0.0.1", 7946)
A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)
C: Address = ("10.0.0.4", 7946)
ORIGIN: Address = ("10.0.0.9", 7946)
T: Address = ("10.0.0.8", 7946)


def _start_probe_and_time_out_direct(
    clock: FakeClock, transport: FakeTransport, det: FailureDetector
) -> tuple[Address, Ping]:
    """Run one tick, capture the target and its ping, and reach the direct deadline."""
    det.tick()
    target = transport.sent[0][0]
    ping = transport.to(target)[0]
    assert isinstance(ping, Ping)
    transport.clear()
    clock.advance(0.3)  # reach the direct deadline
    det.check()
    return target, ping


class TestFallingBackToIndirect:
    def test_a_direct_timeout_asks_k_peers_for_help(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A, B, C])
        det = make_detector(
            membership, transport, clock, seed=1, probe_timeout=0.3, indirect_probes=2
        )

        target, ping = _start_probe_and_time_out_direct(clock, transport, det)

        requests = transport.sent
        assert {dest for dest, _ in requests} == {A, B, C} - {target}
        for _dest, msg in requests:
            assert isinstance(msg, PingReq)
            assert msg.target == target
            assert msg.seq == ping.seq  # carries our probe's seq for matching back
            assert msg.source == ME
        # Help was requested, so the target is not suspected yet.
        assert state_of(membership, target) == MemberState.ALIVE

    def test_k_caps_how_many_helpers_we_ask(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A, B, C])
        det = make_detector(
            membership, transport, clock, seed=2, probe_timeout=0.3, indirect_probes=1
        )

        _start_probe_and_time_out_direct(clock, transport, det)

        assert len(transport.sent) == 1  # only one helper asked

    def test_a_relayed_ack_rescues_the_target(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A, B, C])
        det = make_detector(
            membership, transport, clock, seed=1, probe_timeout=0.3, indirect_probes=2
        )

        target, ping = _start_probe_and_time_out_direct(clock, transport, det)
        # A helper reaches the target and forwards its ack back to us.
        det.receive(Ack(seq=ping.seq, source=target))

        clock.advance(0.7)  # run out the rest of the period
        det.check()

        assert state_of(membership, target) == MemberState.ALIVE

    def test_when_direct_and_indirect_both_fail_the_target_is_suspected(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A, B, C])
        det = make_detector(
            membership, transport, clock, seed=1, probe_timeout=0.3, indirect_probes=2
        )

        target, _ping = _start_probe_and_time_out_direct(clock, transport, det)

        clock.advance(0.7)  # reach the end of the period with no ack from anyone
        det.check()

        assert state_of(membership, target) == MemberState.SUSPECT

    def test_with_no_helpers_available_a_direct_timeout_suspects_at_once(self) -> None:
        # Only the target is reachable, so there is no one to relay through.
        clock = FakeClock()
        membership = make_membership(ME, [A])
        det = make_detector(membership, FakeTransport(), clock, probe_timeout=0.3)

        det.tick()
        clock.advance(0.3)
        det.check()

        assert state_of(membership, A) == MemberState.SUSPECT


class TestActingAsARelay:
    def test_a_ping_req_makes_us_ping_the_target(self) -> None:
        transport = FakeTransport()
        det = make_detector(make_membership(ME, []), transport, FakeClock())

        det.receive(PingReq(seq=42, source=ORIGIN, target=T))

        pings = transport.to(T)
        assert len(pings) == 1
        assert isinstance(pings[0], Ping)
        assert pings[0].source == ME

    def test_the_targets_ack_is_forwarded_to_the_origin(self) -> None:
        transport = FakeTransport()
        det = make_detector(make_membership(ME, []), transport, FakeClock())

        det.receive(PingReq(seq=42, source=ORIGIN, target=T))
        relay_ping = transport.to(T)[0]
        assert isinstance(relay_ping, Ping)
        transport.clear()

        det.receive(Ack(seq=relay_ping.seq, source=T))

        assert transport.to(ORIGIN) == [Ack(seq=42, source=T)]

    def test_an_unrelated_ack_is_simply_ignored(self) -> None:
        transport = FakeTransport()
        det = make_detector(make_membership(ME, []), transport, FakeClock())

        det.receive(Ack(seq=1234, source=T))  # not ours, not relayed

        assert transport.sent == []
