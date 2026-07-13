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

_CONNECT_TIMEOUT = 1.0
_SCRAPE_TIMEOUT = 1.0


def tcp_probe(node: CardanoNode) -> bool:
    """Return True if we can open a TCP connection to the node's n2n port."""
    try:
        with socket.create_connection((node.host, node.n2n_port), _CONNECT_TIMEOUT):
            return True
    except OSError:
        return False


def prometheus_metric(node: CardanoNode, name: str) -> float | None:
    """Scrape a single Prometheus counter from the node, or None if unavailable.

    Used by the web view to show, for example, each node's current block height.
    Prometheus text format is one ``metric_name value`` per line, so we scan for
    the line whose first token matches ``name``.
    """
    if node.prometheus_port is None:
        return None
    url = f"http://{node.host}:{node.prometheus_port}/metrics"
    try:
        with urllib.request.urlopen(url, timeout=_SCRAPE_TIMEOUT) as response:
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError):
        return None
    for line in body.splitlines():
        if line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2 and parts[0] == name:
            try:
                return float(parts[1])
            except ValueError:
                return None
    return None
