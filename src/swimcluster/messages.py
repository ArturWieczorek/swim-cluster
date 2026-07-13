"""The messages nodes send each other.

In this chapter there are just two: a `Ping` ("are you there?") and an `Ack`
("yes, I am"). Later chapters add an indirect ping (`PingReq`) and let every
message carry gossip. For now these are plain Python objects; turning them into
bytes for a real socket is the job of chapter 06.

Every message carries the ``source`` address of the sender, which is where a
reply should go. That keeps the transport simple: to answer a message, send to
its ``source``.
"""

from dataclasses import dataclass, field

from swimcluster.membership import Address, Member

# Membership updates piggybacked on a message. This is the "infection" in
# infection-style dissemination (chapter 05): every message carries a little
# recent news. Before chapter 05 the field is simply always empty.
Gossip = tuple[Member, ...]


@dataclass(frozen=True)
class Ping:
    """A direct liveness probe: "reply to probe number ``seq``"."""

    seq: int
    source: Address
    gossip: Gossip = field(default_factory=tuple)


@dataclass(frozen=True)
class Ack:
    """The reply to a `Ping` (or to an indirect probe): "I am alive"."""

    seq: int
    source: Address
    gossip: Gossip = field(default_factory=tuple)


@dataclass(frozen=True)
class PingReq:
    """An indirect probe: "please ping ``target`` for me and relay its reply".

    Sent by a node whose direct ping went unanswered, to a few other peers who
    might still be able to reach the target. ``seq`` is the sender's own probe
    sequence number, so that a relayed ack can be matched back to the probe that
    asked for it.
    """

    seq: int
    source: Address
    target: Address
    gossip: Gossip = field(default_factory=tuple)


# The set of things that can travel between nodes. It grows in later chapters.
Message = Ping | Ack | PingReq
