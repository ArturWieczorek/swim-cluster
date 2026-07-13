"""Small fakes and builders shared across the test suite.

Keeping these in one place means every test drives the detector the same way: a
fake transport that just records what was sent, and a helper that wires up a
detector with some known peers.
"""

import random

from swimcluster.clock import Clock
from swimcluster.detector import FailureDetector
from swimcluster.membership import Address, Member, Membership, MemberState
from swimcluster.messages import Message
from swimcluster.transport import Transport


class FakeTransport:
    """A transport that records outgoing messages instead of sending them.

    Satisfies the `Transport` protocol. Tests inspect ``sent`` to see exactly
    what the detector tried to send, and to whom.
    """

    def __init__(self) -> None:
        self.sent: list[tuple[Address, Message]] = []

    def send(self, dest: Address, message: Message) -> None:
        self.sent.append((dest, message))

    def to(self, dest: Address) -> list[Message]:
        """Every message sent to ``dest``, in order."""
        return [msg for d, msg in self.sent if d == dest]

    def clear(self) -> None:
        self.sent.clear()


def state_of(membership: Membership, address: Address) -> MemberState:
    """The state of a known member, asserting it is in fact known.

    A tiny convenience so tests can read a state without repeating the
    "is it None?" dance the type checker (rightly) insists on.
    """
    member = membership.get(address)
    assert member is not None, f"expected {address} to be a known member"
    return member.state


def make_membership(me: Address, alive_peers: list[Address]) -> Membership:
    """A membership seeded with ``me`` plus some peers, all ALIVE at incarnation 0."""
    membership = Membership(me)
    for peer in alive_peers:
        membership.apply(Member(address=peer, state=MemberState.ALIVE, incarnation=0))
    return membership


def make_detector(
    membership: Membership,
    transport: Transport,
    clock: Clock,
    *,
    seed: int = 0,
    period: float = 1.0,
    probe_timeout: float = 0.3,
    indirect_probes: int = 3,
    suspicion_timeout: float = 3.0,
) -> FailureDetector:
    """A detector wired to the given membership, with a seeded, reproducible rng."""
    return FailureDetector(
        membership.me,
        membership,
        transport,
        clock,
        period=period,
        probe_timeout=probe_timeout,
        indirect_probes=indirect_probes,
        suspicion_timeout=suspicion_timeout,
        rng=random.Random(seed),
    )
