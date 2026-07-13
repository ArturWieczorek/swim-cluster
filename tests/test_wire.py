"""Tests for the wire format (chapter 06).

The key property is a **round trip**: encode a message, decode the bytes, and get
back exactly what we started with. We also check that malformed bytes are
rejected rather than silently misread.
"""

import pytest

from swimcluster.membership import Address, Member, MemberState
from swimcluster.messages import Ack, Message, Ping, PingReq
from swimcluster.wire import decode, encode

A: Address = ("10.0.0.2", 7946)
B: Address = ("192.168.1.50", 3001)
C: Address = ("127.0.0.1", 65000)

GOSSIP = (
    Member(address=B, state=MemberState.SUSPECT, incarnation=7),
    Member(address=C, state=MemberState.DEAD, incarnation=0),
)


class TestRoundTrip:
    @pytest.mark.parametrize(
        "message",
        [
            Ping(seq=1, source=A),
            Ack(seq=2, source=A),
            PingReq(seq=3, source=A, target=B),
            Ping(seq=4, source=A, gossip=GOSSIP),
            Ack(seq=5, source=C, gossip=GOSSIP),
            PingReq(seq=6, source=A, target=B, gossip=GOSSIP),
        ],
    )
    def test_encode_then_decode_returns_the_original(self, message: Message) -> None:
        assert decode(encode(message)) == message

    def test_every_state_survives_the_trip(self) -> None:
        for state in MemberState:
            member = Member(address=B, state=state, incarnation=99)
            message = Ping(seq=1, source=A, gossip=(member,))
            decoded = decode(encode(message))
            assert isinstance(decoded, Ping)
            assert decoded.gossip == (member,)

    def test_a_large_sequence_number_survives(self) -> None:
        message = Ping(seq=4_000_000_000, source=A)  # near the 32-bit ceiling
        assert decode(encode(message)) == message


class TestRejectingGarbage:
    def test_an_unknown_message_type_is_rejected(self) -> None:
        good = encode(Ping(seq=1, source=A))
        broken = bytes([99]) + good[1:]  # overwrite the type byte
        with pytest.raises(ValueError, match="unknown message type"):
            decode(broken)

    def test_a_truncated_packet_is_rejected(self) -> None:
        good = encode(Ping(seq=1, source=A))
        with pytest.raises(ValueError, match="truncated"):
            decode(good[:-2])

    def test_trailing_bytes_are_rejected(self) -> None:
        good = encode(Ack(seq=1, source=A))
        with pytest.raises(ValueError, match="trailing"):
            decode(good + b"\x00\x00")

    def test_an_unknown_member_state_is_rejected(self) -> None:
        # A ping with a one-member gossip list whose state code is invalid.
        member = Member(address=B, state=MemberState.ALIVE, incarnation=0)
        raw = bytearray(encode(Ping(seq=1, source=A, gossip=(member,))))
        # Layout: tag(1) seq(4) source-address gossip-count(1) then the member,
        # whose first byte is the state code. Corrupt that byte.
        source_address_len = 2 + len(A[0].encode("utf-8")) + 2
        state_code_index = 1 + 4 + source_address_len + 1
        raw[state_code_index] = 250
        with pytest.raises(ValueError, match="member state code"):
            decode(bytes(raw))
