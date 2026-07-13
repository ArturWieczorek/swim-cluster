"""Tests for gossip riding along on the detector's messages (chapter 05).

We check two directions: that a change we make is attached to our next outgoing
message, and that gossip we receive teaches us about members we have never
probed. Then a small two-node hand-off shows news actually crossing the wire.
"""

from swimcluster.clock import FakeClock
from swimcluster.membership import Address, Member, MemberState
from swimcluster.messages import Ping
from tests.support import FakeTransport, make_detector, make_membership, state_of

ME: Address = ("10.0.0.1", 7946)
A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)


def suspect(addr: Address, inc: int) -> Member:
    return Member(address=addr, state=MemberState.SUSPECT, incarnation=inc)


class TestOutgoingGossip:
    def test_a_suspicion_rides_along_on_the_next_ping(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A, B])
        det = make_detector(membership, transport, clock, seed=1, probe_timeout=0.3)

        # Learn (from gossip) that A is suspected; this queues it for spreading.
        det.handle_update(suspect(A, 0))
        transport.clear()

        det.tick()  # probes someone and piggybacks the news
        pings = [m for _d, m in transport.sent if isinstance(m, Ping)]
        assert pings, "expected a ping to be sent"
        assert suspect(A, 0) in pings[0].gossip


class TestAnnouncing:
    def test_announce_puts_our_own_record_on_the_next_message(self) -> None:
        clock = FakeClock()
        transport = FakeTransport()
        membership = make_membership(ME, [A])
        det = make_detector(membership, transport, clock, seed=1)

        det.announce()
        det.tick()  # probes A, piggybacking our announcement

        pings = [m for _d, m in transport.sent if isinstance(m, Ping)]
        assert pings
        me_alive = Member(address=ME, state=MemberState.ALIVE, incarnation=0)
        assert me_alive in pings[0].gossip


class TestIncomingGossip:
    def test_gossip_on_an_incoming_message_teaches_us(self) -> None:
        transport = FakeTransport()
        membership = make_membership(ME, [])  # we do not know B at all
        det = make_detector(membership, transport, FakeClock())

        # A ping arrives from A, carrying news about B.
        det.receive(Ping(seq=1, source=A, gossip=(suspect(B, 2),)))

        assert state_of(membership, B) == MemberState.SUSPECT


class TestNewsCrossesTheWire:
    def test_one_node_teaches_another_through_a_probe(self) -> None:
        # Node ME knows A is suspected. It probes A's neighbour B, and the ping
        # it sends should carry the suspicion, so B learns it.
        clock = FakeClock()
        me_transport = FakeTransport()
        me_membership = make_membership(ME, [A, B])
        me_det = make_detector(me_membership, me_transport, clock, seed=1, probe_timeout=0.3)

        b_transport = FakeTransport()
        b_membership = make_membership(B, [ME])
        b_det = make_detector(b_membership, b_transport, FakeClock())

        me_det.handle_update(suspect(A, 0))
        me_transport.clear()

        # Keep probing until ME happens to ping B, then deliver that ping to B.
        for _ in range(10):
            me_det.tick()
            for dest, msg in me_transport.sent:
                if dest == B and isinstance(msg, Ping):
                    b_det.receive(msg)
            me_transport.clear()
            if b_membership.get(A) is not None:
                break

        assert state_of(b_membership, A) == MemberState.SUSPECT
