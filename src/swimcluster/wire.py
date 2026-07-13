"""The wire format: turning messages into bytes and back.

A `Ping` is a nice Python object, but a UDP socket only carries bytes. This
module defines exactly how a message becomes a sequence of bytes, and how those
bytes are read back into a message. Both ends of a conversation must agree on
this layout to the bit, which is what makes it a *protocol*.

We use a small, explicit binary format built with `struct`. Every message starts
the same way and then varies by type:

```
   byte 0        : message type   (1 = Ping, 2 = Ack, 3 = PingReq)
   bytes 1..4    : seq            (unsigned 32-bit, big-endian)
   then          : source address
   (PingReq only): target address
   then          : gossip: a 1-byte count, then that many members

   an address is:  2-byte host length, host (UTF-8), 2-byte port
   a member is  :  1-byte state, 4-byte incarnation, then an address
```

Big-endian ("network byte order", the `!` in the struct formats) is the
convention for anything that travels between machines, so both sides read
multi-byte numbers the same way regardless of their own hardware.
"""

import struct

from swimcluster.membership import Address, Member, MemberState
from swimcluster.messages import Ack, Message, Ping, PingReq

_PING = 1
_ACK = 2
_PINGREQ = 3

_STATE_TO_CODE = {
    MemberState.ALIVE: 0,
    MemberState.SUSPECT: 1,
    MemberState.DEAD: 2,
    MemberState.LEFT: 3,
}
_CODE_TO_STATE = {code: state for state, code in _STATE_TO_CODE.items()}


def encode(message: Message) -> bytes:
    """Serialize a message to bytes for the wire."""
    if isinstance(message, Ping):
        head = struct.pack("!BI", _PING, message.seq)
        return head + _encode_address(message.source) + _encode_gossip(message.gossip)
    if isinstance(message, Ack):
        head = struct.pack("!BI", _ACK, message.seq)
        return head + _encode_address(message.source) + _encode_gossip(message.gossip)
    head = struct.pack("!BI", _PINGREQ, message.seq)
    return (
        head
        + _encode_address(message.source)
        + _encode_address(message.target)
        + _encode_gossip(message.gossip)
    )


def decode(data: bytes) -> Message:
    """Parse bytes from the wire back into a message.

    Raises ``ValueError`` on anything malformed: an unknown type, a truncated
    packet, or trailing bytes that do not belong.
    """
    reader = _Reader(data)
    tag = reader.uint8()
    seq = reader.uint32()
    source = reader.address()
    if tag == _PING:
        message: Message = Ping(seq=seq, source=source, gossip=reader.gossip())
    elif tag == _ACK:
        message = Ack(seq=seq, source=source, gossip=reader.gossip())
    elif tag == _PINGREQ:
        target = reader.address()
        message = PingReq(seq=seq, source=source, target=target, gossip=reader.gossip())
    else:
        msg = f"unknown message type: {tag}"
        raise ValueError(msg)
    reader.expect_end()
    return message


def _encode_str(text: str) -> bytes:
    raw = text.encode("utf-8")
    return struct.pack("!H", len(raw)) + raw


def _encode_address(address: Address) -> bytes:
    host, port = address
    return _encode_str(host) + struct.pack("!H", port)


def _encode_member(member: Member) -> bytes:
    head = struct.pack("!BI", _STATE_TO_CODE[member.state], member.incarnation)
    return head + _encode_address(member.address)


def _encode_gossip(gossip: tuple[Member, ...]) -> bytes:
    out = struct.pack("!B", len(gossip))
    for member in gossip:
        out += _encode_member(member)
    return out


class _Reader:
    """A tiny cursor over a byte string, with a read for each wire shape."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    def _take(self, count: int) -> bytes:
        end = self._pos + count
        if end > len(self._data):
            msg = "packet is truncated"
            raise ValueError(msg)
        chunk = self._data[self._pos : end]
        self._pos = end
        return chunk

    def uint8(self) -> int:
        return int(struct.unpack("!B", self._take(1))[0])

    def uint16(self) -> int:
        return int(struct.unpack("!H", self._take(2))[0])

    def uint32(self) -> int:
        return int(struct.unpack("!I", self._take(4))[0])

    def string(self) -> str:
        length = self.uint16()
        return self._take(length).decode("utf-8")

    def address(self) -> Address:
        host = self.string()
        port = self.uint16()
        return (host, port)

    def member(self) -> Member:
        code = self.uint8()
        if code not in _CODE_TO_STATE:
            msg = f"unknown member state code: {code}"
            raise ValueError(msg)
        incarnation = self.uint32()
        return Member(
            address=self.address(),
            state=_CODE_TO_STATE[code],
            incarnation=incarnation,
        )

    def gossip(self) -> tuple[Member, ...]:
        count = self.uint8()
        return tuple(self.member() for _ in range(count))

    def expect_end(self) -> None:
        if self._pos != len(self._data):
            msg = "trailing bytes after message"
            raise ValueError(msg)
