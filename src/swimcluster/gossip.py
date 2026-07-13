"""Infection-style dissemination: how news spreads without a broadcast.

When something changes (a member joins, is suspected, dies, or refutes a rumor),
we do not shout it to the whole cluster. That would not scale. Instead we behave
like an infection: we attach a few recent updates to the probe messages we are
sending anyway, and every node that catches an update passes it on to the peers
*it* probes next. In a handful of rounds, everyone has heard.

This module is the buffer of updates waiting to be spread. Two rules keep it
honest:

- **Freshest news only.** If we already hold an update for a member and a newer
  one arrives (by the chapter 01 merge rule), the new one replaces it and its
  spread count resets. Stale updates are dropped on arrival.
- **Spread each update a bounded number of times, then forget it.** An update is
  piggybacked at most a few times, scaled to the log of the cluster size, so that
  it reaches everyone with high probability but does not circulate forever.
  Updates that have been spread the fewest times are sent first, so new news
  never starves behind old.
"""

import math
from dataclasses import dataclass

from swimcluster.membership import Address, Member


@dataclass
class _Entry:
    """One update waiting to be spread, and how many times it has gone out."""

    member: Member
    transmits: int = 0


class Gossip:
    """A buffer of membership updates to piggyback on outgoing messages.

    Parameters:
        multiplier: scales how many times each update is spread. The bound is
            ``multiplier * ceil(log2(cluster_size + 1))``, the standard
            log-scaled fan-out that gives high-probability full coverage.
    """

    def __init__(self, *, multiplier: int = 3) -> None:
        self._multiplier = multiplier
        self._entries: dict[Address, _Entry] = {}

    def add(self, member: Member) -> None:
        """Queue an update to be spread, keeping only the freshest per member."""
        existing = self._entries.get(member.address)
        if existing is None or member.supersedes(existing.member):
            self._entries[member.address] = _Entry(member=member)

    def pending(self) -> int:
        """How many updates are currently waiting to be spread."""
        return len(self._entries)

    def take(self, cluster_size: int, limit: int) -> list[Member]:
        """Pull up to ``limit`` updates to attach to one outgoing message.

        Least-spread updates come first. Each returned update has its spread
        count bumped, and any that reach the bound are dropped from the buffer.
        """
        max_transmits = self._max_transmissions(cluster_size)
        chosen = sorted(self._entries.values(), key=lambda e: e.transmits)[:limit]
        out: list[Member] = []
        for entry in chosen:
            out.append(entry.member)
            entry.transmits += 1
            if entry.transmits >= max_transmits:
                del self._entries[entry.member.address]
        return out

    def _max_transmissions(self, cluster_size: int) -> int:
        return self._multiplier * max(1, math.ceil(math.log2(cluster_size + 1)))
