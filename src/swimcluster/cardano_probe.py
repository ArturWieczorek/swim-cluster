"""Real liveness checks against Cardano nodes.

These are the functions that actually touch the network: opening a TCP connection
to a node's node-to-node port, and scraping a counter from its Prometheus
endpoint. They are injected into the `CardanoMonitor` as its prober, so the
monitor itself stays pure and testable while this thin module does the I/O. Like
the socket transport, it is excluded from the unit-coverage gate.

Why a TCP connect for liveness? A running cardano-node listens for peers on its
node-to-node port. If we can complete a TCP handshake there, the process is up
and accepting connections; if the connection is refused or times out, it is down
or unreachable. That is a simple, honest liveness signal that needs no Cardano
protocol knowledge at all.
"""

import socket
import urllib.error
import urllib.request

from swimcluster.cardano import CardanoNode
from swimcluster.health import NodeMetrics

_CONNECT_TIMEOUT = 1.0
_SCRAPE_TIMEOUT = 1.0

# The Prometheus metric names a cardano-node exposes, confirmed against a running
# local_fast node. These are published by default; no extra tracer config needed.
_BLOCK_METRIC = "cardano_node_metrics_blockNum_int"
_EPOCH_METRIC = "cardano_node_metrics_epoch_int"
_PEERS_METRIC = "cardano_node_metrics_peerSelection_ActivePeers_int"
_MEMPOOL_METRIC = "cardano_node_metrics_txsInMempool_int"


def tcp_probe(node: CardanoNode) -> bool:
    """Return True if we can open a TCP connection to the node's n2n port."""
    try:
        with socket.create_connection((node.host, node.n2n_port), _CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def _fetch_metrics(node: CardanoNode) -> dict[str, float] | None:
    """Scrape and parse a node's whole Prometheus page into a name -> value map.

    Prometheus text format is one ``metric_name value`` per line. Returns None if
    the node has no Prometheus port or the scrape fails (down, refused, timeout).
    """
    if node.prometheus_port is None:
        return None
    # The scheme is hard-coded to http, so the S310 audit-url-open concern (a
    # user-supplied file:/custom scheme) cannot apply; connecting to an
    # operator-named host is the whole point of the probe.
    url = f"http://{node.host}:{node.prometheus_port}/metrics"
    try:
        with urllib.request.urlopen(url, timeout=_SCRAPE_TIMEOUT) as response:  # noqa: S310
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError):
        return None
    values: dict[str, float] = {}
    for line in body.splitlines():
        if line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            try:
                values[parts[0]] = float(parts[1])
            except ValueError:
                continue
    return values


def node_metrics(node: CardanoNode) -> NodeMetrics:
    """Read a node's block height, active peers, and mempool size in one scrape.

    Any metric that is missing (or the whole scrape, if the node is down) comes
    back as None, which the health tracker treats as "unknown, not stalled".
    """
    values = _fetch_metrics(node)
    if values is None:
        return NodeMetrics()

    def as_int(name: str) -> int | None:
        value = values.get(name)
        return int(value) if value is not None else None

    return NodeMetrics(
        block_no=as_int(_BLOCK_METRIC),
        epoch=as_int(_EPOCH_METRIC),
        peers=as_int(_PEERS_METRIC),
        mempool_txs=as_int(_MEMPOOL_METRIC),
    )
