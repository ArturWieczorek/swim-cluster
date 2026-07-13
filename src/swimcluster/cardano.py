"""Pointing the failure detector at a real local Cardano testnet.

This is where the generic protocol meets something real. Instead of inventing
nodes, we discover the four ``cardano-node`` processes that a local
[cardonnay](https://pypi.org/project/cardonnay/) ``local_fast`` testnet runs
(``bft1``, ``pool1``, ``pool2``, ``pool3``), check whether each one is up, and
feed those observations into the very same SWIM failure detector we built.

A fair question: is this SWIM as the paper intends? Not quite, and the course is
honest about it (see chapter 11). Cardano nodes do not speak our protocol, so we
cannot exchange SWIM pings with them. What we reuse is the failure detector's
*state machine*: ALIVE, a timed SUSPECT, then DEAD, with recovery. We observe
each node directly (a TCP connection to its node-to-node port) and report the
result with `report_reachable` / `report_unreachable`. The detector's suspicion
timer does the rest. Gossip and indirect probes are simply unused here, because a
single monitor observes every node from one vantage point.

Two things live in this module, both pure and testable:

- `discover`: read a cardonnay state directory and return the nodes it describes.
- `CardanoMonitor`: hold those nodes, poll their liveness through an injected
  prober, and expose the membership as snapshots for the dashboard.

The real TCP probe (actual sockets) lives in ``cardano_probe.py`` and is injected
in, so everything here stays deterministic under test.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from swimcluster.clock import Clock
from swimcluster.detector import FailureDetector
from swimcluster.health import HealthTracker, NodeMetrics, NodeStats
from swimcluster.membership import Address, Member, Membership, MemberState
from swimcluster.messages import Message

_PORT_RE = re.compile(r"--port\s+(\d+)")
_HOST_RE = re.compile(r"--host-addr\s+(\S+)")
_PROMETHEUS_RE = re.compile(r"PrometheusSimple\s+(\S+)\s+(\d+)")

# The address the monitor advertises as itself. It is never one of the observed
# nodes, and it is hidden from snapshots.
_OBSERVER: Address = ("cardano-monitor", 0)


@dataclass(frozen=True)
class CardanoNode:
    """One discovered cardano-node process."""

    name: str
    host: str
    n2n_port: int
    prometheus_port: int | None = None

    @property
    def address(self) -> Address:
        """The node-to-node address, used as this node's identity in SWIM."""
        return (self.host, self.n2n_port)


# A liveness check: given a node, is it up? Injected so tests can fake it.
Prober = Callable[[CardanoNode], bool]

# An optional metrics read: given a node, its current `NodeMetrics`. Injected,
# so tests use a fake and the gate stays honest.
MetricsReader = Callable[[CardanoNode], NodeMetrics]


def parse_node_spec(spec: str) -> CardanoNode:
    """Parse a ``name=host:port[:prometheus_port]`` string into a `CardanoNode`.

    This is the second way to build the node list (the first being `discover`),
    for pointing the monitor at nodes it cannot find on disk, such as preprod or
    remote relays. The Prometheus port is optional: without it, that node's
    health metrics are simply left blank.
    """
    name, sep, address = spec.partition("=")
    name = name.strip()
    if not sep or not name:
        msg = f"node spec must look like 'name=host:port', got {spec!r}"
        raise ValueError(msg)
    parts = address.split(":")
    if len(parts) not in (2, 3):
        msg = f"node address must be 'host:port' or 'host:port:prometheus', got {address!r}"
        raise ValueError(msg)
    host = parts[0].strip()
    if not host:
        msg = f"node spec {spec!r} is missing a host"
        raise ValueError(msg)
    n2n_port = _parse_port(parts[1], spec)
    prometheus_port = _parse_port(parts[2], spec) if len(parts) == 3 else None
    return CardanoNode(name=name, host=host, n2n_port=n2n_port, prometheus_port=prometheus_port)


def parse_nodes_file(text: str) -> list[CardanoNode]:
    """Parse a file of node specs, one ``name=host:port[:prometheus_port]`` per line.

    Blank lines and ``#`` comments are ignored.
    """
    nodes = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        nodes.append(parse_node_spec(line))
    return nodes


def _parse_port(text: str, spec: str) -> int:
    try:
        return int(text.strip())
    except ValueError:
        msg = f"port must be a number in node spec {spec!r}, got {text.strip()!r}"
        raise ValueError(msg) from None


def discover(state_dir: Path) -> list[CardanoNode]:
    """Find the cardano-node processes described by a cardonnay state directory.

    For each ``config-<name>.json`` with a matching ``cardano-node-<name>`` run
    script, we read the node-to-node host and port from the run script and the
    Prometheus port from the config. Nodes are returned sorted by name.
    """
    if not state_dir.is_dir():
        msg = f"cluster state directory not found: {state_dir}"
        raise FileNotFoundError(msg)

    nodes: list[CardanoNode] = []
    for config_path in sorted(state_dir.glob("config-*.json")):
        name = config_path.stem[len("config-") :]
        run_script = state_dir / f"cardano-node-{name}"
        if not run_script.exists():
            continue
        run_text = run_script.read_text()
        host_match = _HOST_RE.search(run_text)
        port_match = _PORT_RE.search(run_text)
        if host_match is None or port_match is None:
            continue
        prometheus_match = _PROMETHEUS_RE.search(config_path.read_text())
        nodes.append(
            CardanoNode(
                name=name,
                host=host_match.group(1),
                n2n_port=int(port_match.group(1)),
                prometheus_port=(int(prometheus_match.group(2)) if prometheus_match else None),
            )
        )
    return nodes


class _NullTransport:
    """A transport that discards messages.

    The monitor drives the detector purely through direct observations, which
    never send anything, so a real socket would be dead weight. This satisfies
    the detector's `Transport` dependency and does nothing.
    """

    def send(self, dest: Address, message: Message) -> None:
        return None


class CardanoMonitor:
    """Watches a set of Cardano nodes and reports their health as membership.

    Parameters:
        nodes: the nodes to watch (from `discover`).
        prober: a liveness check; returns True if a node is up.
        clock: the source of time for the suspicion timer.
        suspicion_timeout: how long an unreachable node stays SUSPECT before it
            is declared DEAD.
        metrics_reader: optional read of (block height, active peers) per node.
            When given, the monitor also tracks progress and flags stalled nodes.
        stall_after: seconds a reachable node's block height may stay frozen
            before it is flagged as stalled.
    """

    def __init__(
        self,
        nodes: list[CardanoNode],
        prober: Prober,
        clock: Clock,
        *,
        suspicion_timeout: float = 3.0,
        metrics_reader: MetricsReader | None = None,
        stall_after: float = 30.0,
    ) -> None:
        self._nodes = nodes
        self._by_address = {node.address: node for node in nodes}
        self._prober = prober
        self._metrics_reader = metrics_reader
        self._health = HealthTracker(clock, stall_after=stall_after)
        self._stats: dict[Address, NodeStats] = {}
        self._membership = Membership(_OBSERVER)
        self._detector = FailureDetector(
            _OBSERVER,
            self._membership,
            _NullTransport(),
            clock,
            suspicion_timeout=suspicion_timeout,
        )

    def poll(self) -> None:
        """Check every node once, collect metrics, and advance suspicion timers."""
        for node in self._nodes:
            if self._prober(node):
                self._detector.report_reachable(node.address)
                self._read_metrics(node)
            else:
                self._report_down(node)
                self._drop_metrics(node)
        self._detector.check()

    def _report_down(self, node: CardanoNode) -> None:
        """Record a node as unreachable, making sure it is visible either way.

        A node that was alive is suspected as usual. A configured node that has
        never once been reachable (say, a remote relay that is down from the
        start) would otherwise never enter the view at all, so we seed it as
        SUSPECT, which the suspicion timer then carries to DEAD like any other.
        """
        if self._membership.get(node.address) is None:
            self._detector.handle_update(
                Member(address=node.address, state=MemberState.SUSPECT, incarnation=0)
            )
        else:
            self._detector.report_unreachable(node.address)

    def _read_metrics(self, node: CardanoNode) -> None:
        if self._metrics_reader is None:
            return
        metrics = self._metrics_reader(node)
        self._stats[node.address] = self._health.observe(node.address, metrics)

    def _drop_metrics(self, node: CardanoNode) -> None:
        if self._metrics_reader is None:
            return
        self._health.forget(node.address)
        self._stats.pop(node.address, None)

    def stats_of(self, address: Address) -> NodeStats | None:
        """The latest progress metrics for a node, or None if not collected."""
        return self._stats.get(address)

    def members(self) -> list[Member]:
        """The current view of the nodes, without the synthetic observer."""
        return [m for m in self._membership.members() if m.address != _OBSERVER]

    def snapshot(self) -> list[Member]:
        """Poll, then report: the source interface the dashboard consumes."""
        self.poll()
        return self.members()

    def name_of(self, address: Address) -> str:
        """The friendly node name for an address, for the dashboard."""
        node = self._by_address.get(address)
        return node.name if node is not None else f"{address[0]}:{address[1]}"
