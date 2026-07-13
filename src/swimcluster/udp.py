"""A real transport: SWIM messages over a UDP socket.

This is the first code in the project that touches the outside world. Everything
until now was pure logic we could test by hand. A UDP socket cannot be, not
deterministically, so this module is deliberately thin: it encodes a message and
sends it, or receives bytes and decodes them. All the interesting behavior lives
in the detector, which does not know or care that the transport is real.

UDP is the right fit for SWIM. It is connectionless and lossy, which sounds bad
but is exactly what the protocol already assumes: a lost packet is just a probe
that goes unanswered, and the failure detector is built to tolerate that. There
is no connection to set up or tear down, so a node can fire a probe at any peer
at any time.

Because it opens a real socket, this module is excluded from the unit-test
coverage gate and is exercised by an integration test instead (see
``tests/test_udp.py``), the same way a database client would be.
"""

import contextlib
import socket

from swimcluster.membership import Address
from swimcluster.messages import Message
from swimcluster.wire import decode, encode

# UDP datagrams on a loopback or LAN comfortably fit our small messages; this is
# a generous ceiling on how many bytes we will read at once.
_MAX_DATAGRAM = 65535


class UdpTransport:
    """A `Transport` backed by a bound UDP socket.

    The address it binds is the address this node advertises as itself, so peers
    know where to send replies.
    """

    def __init__(self, bind: Address) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(bind)

    @property
    def address(self) -> Address:
        """The actual bound address, useful when the port was chosen as 0."""
        host, port = self._sock.getsockname()
        return (host, port)

    def send(self, dest: Address, message: Message) -> None:
        # UDP is best-effort. A datagram to an address that is momentarily
        # unreachable (a peer that just died) is simply lost, which is exactly
        # what the failure detector is built to cope with, so we never raise.
        with contextlib.suppress(OSError):
            self._sock.sendto(encode(message), dest)

    def receive(self, timeout: float | None = None) -> Message | None:
        """Wait for one datagram and decode it, or return ``None`` if none came.

        A timeout returns ``None``. So does any transient socket error, such as
        the loopback "connection refused" that follows sending to a port that has
        just closed. Both mean the same thing to us: no message this round.
        """
        self._sock.settimeout(timeout)
        try:
            data, _sender = self._sock.recvfrom(_MAX_DATAGRAM)
        except OSError:
            return None
        return decode(data)

    def close(self) -> None:
        self._sock.close()
