"""Integration tests for the real UDP transport (chapter 06).

These open actual sockets on the loopback interface, so they are marked
``integration`` and skipped by ``make test`` / the coverage gate. Run them with
``make test-integration``.
"""

from collections.abc import Iterator

import pytest

from swimcluster.membership import Address, Member, MemberState
from swimcluster.messages import Ack, Ping, PingReq
from swimcluster.udp import UdpTransport

LOOPBACK = "127.0.0.1"


@pytest.fixture
def pair() -> Iterator[tuple[UdpTransport, UdpTransport]]:
    # Bind to port 0 so the OS hands us free ports.
    a = UdpTransport((LOOPBACK, 0))
    b = UdpTransport((LOOPBACK, 0))
    yield a, b
    a.close()
    b.close()


@pytest.mark.integration
class TestUdpRoundTrip:
    def test_a_ping_travels_and_arrives_intact(
        self, pair: tuple[UdpTransport, UdpTransport]
    ) -> None:
        a, b = pair
        sender: Address = a.address
        message = Ping(seq=1, source=sender)

        a.send(b.address, message)
        received = b.receive(timeout=2.0)

        assert received == message

    def test_a_message_with_gossip_arrives_intact(
        self, pair: tuple[UdpTransport, UdpTransport]
    ) -> None:
        a, b = pair
        gossip = (Member(address=("10.0.0.9", 7946), state=MemberState.SUSPECT, incarnation=3),)
        message = PingReq(seq=42, source=a.address, target=("10.0.0.8", 7946), gossip=gossip)

        a.send(b.address, message)

        assert b.receive(timeout=2.0) == message

    def test_receive_times_out_when_nothing_arrives(
        self, pair: tuple[UdpTransport, UdpTransport]
    ) -> None:
        _a, b = pair
        assert b.receive(timeout=0.1) is None

    def test_a_reply_can_be_sent_back_to_the_source(
        self, pair: tuple[UdpTransport, UdpTransport]
    ) -> None:
        a, b = pair
        a.send(b.address, Ping(seq=7, source=a.address))
        got = b.receive(timeout=2.0)
        assert isinstance(got, Ping)

        b.send(got.source, Ack(seq=got.seq, source=b.address))
        reply = a.receive(timeout=2.0)

        assert reply == Ack(seq=7, source=b.address)
