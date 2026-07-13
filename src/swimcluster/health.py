"""Richer node health: not just "is it up?" but "is it making progress?".

Liveness (a port that accepts connections) is a low bar. A Cardano node can be
up, its port open, and yet be stuck: not applying new blocks, falling behind the
chain. The failure detector cannot see that, because from the network the node
answers fine. This module adds the missing signal by reading a few numbers each
node publishes on its Prometheus endpoint and watching whether its block height
keeps climbing.

Two small records keep the design tidy and extensible:

- `NodeMetrics` is a *raw reading*: the block height, active peer count, and
  mempool transaction count a node currently reports (each optional, in case the
  scrape failed). To add another metric later, add one field here and one where
  it is scraped.
- `NodeStats` is what the dashboard *shows*: those same numbers plus a derived
  ``stalled`` flag.

`HealthTracker` turns readings into stats. It flags ``stalled`` by remembering
when each node's block height last advanced: if it has not moved for longer than
a threshold while the node is still reachable, the node is stalled. Time is
injected (the same `FakeClock` trick as the detector), so this is all pure and
testable.

This is display enrichment layered on top of the SWIM state machine, which is
left completely untouched. Liveness still decides ALIVE / SUSPECT / DEAD;
``stalled`` is extra colour on a node that is technically alive.
"""

from dataclasses import dataclass

from swimcluster.clock import Clock
from swimcluster.membership import Address


@dataclass(frozen=True)
class NodeMetrics:
    """A raw reading of a node's progress metrics. Any field may be None."""

    block_no: int | None = None
    epoch: int | None = None
    peers: int | None = None
    mempool_txs: int | None = None


@dataclass(frozen=True)
class NodeStats:
    """What the dashboard shows for one node: its metrics and whether it is stuck."""

    block_no: int | None
    peers: int | None
    mempool_txs: int | None
    stalled: bool
    epoch: int | None = None


class HealthTracker:
    """Tracks block-height progress per node to flag stalled ones.

    Parameters:
        clock: the source of time.
        stall_after: seconds without the block height advancing, while the node
            is still reachable, before we call it stalled.
    """

    def __init__(self, clock: Clock, *, stall_after: float = 30.0) -> None:
        self._clock = clock
        self._stall_after = stall_after
        self._last_block: dict[Address, int] = {}
        self._last_advance: dict[Address, float] = {}

    def observe(self, address: Address, metrics: NodeMetrics) -> NodeStats:
        """Record a fresh reading for a node and return its current stats."""
        stalled = self._is_stalled(address, metrics.block_no)
        return NodeStats(
            block_no=metrics.block_no,
            epoch=metrics.epoch,
            peers=metrics.peers,
            mempool_txs=metrics.mempool_txs,
            stalled=stalled,
        )

    def forget(self, address: Address) -> None:
        """Drop a node's history, so a node that recovers re-baselines cleanly."""
        self._last_block.pop(address, None)
        self._last_advance.pop(address, None)

    def _is_stalled(self, address: Address, block_no: int | None) -> bool:
        if block_no is None:
            return False  # no usable reading this round; not evidence of a stall
        now = self._clock.now()
        previous = self._last_block.get(address)
        if previous is None or block_no > previous:
            self._last_block[address] = block_no
            self._last_advance[address] = now
            return False
        return (now - self._last_advance[address]) > self._stall_after
