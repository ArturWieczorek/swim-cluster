"""How a node sends a message to another node.

The detector does not care whether a message travels over a real UDP socket or
straight into another object in the same test. It only needs something with a
``send`` method. That "something" is a `Transport`.

Defining this as a `Protocol` (a structural interface) lets us plug in a real
socket-backed transport in chapter 06 and a fake, in-memory one in the tests,
without the detector knowing the difference.
"""

from typing import Protocol

from swimcluster.membership import Address
from swimcluster.messages import Message


class Transport(Protocol):
    """Anything that can deliver a `Message` to an address."""

    def send(self, dest: Address, message: Message) -> None: ...
