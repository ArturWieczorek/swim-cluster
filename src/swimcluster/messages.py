"""The messages nodes send each other.

In this chapter there are just two: a `Ping` ("are you there?") and an `Ack`
("yes, I am"). Later chapters add an indirect ping (`PingReq`) and let every
message carry gossip. For now these are plain Python objects; turning them into
bytes for a real socket is the job of chapter 06.

Every message carries the ``source`` address of the sender, which is where a
reply should go. That keeps the transport simple: to answer a message, send to
its ``source``.
"""

from dataclasses import dataclass

from swimcluster.membership import Address


@dataclass(frozen=True)
class Ping:
    """A direct liveness probe: "reply to probe number ``seq``"."""

    seq: int
    source: Address


@dataclass(frozen=True)
class Ack:
    """The reply to a `Ping` (or to an indirect probe): "I am alive"."""

    seq: int
    source: Address


# The set of things that can travel between nodes. It grows in later chapters.
Message = Ping | Ack
