"""Integration tests for the real liveness probe (chapter 09).

We do not need a Cardano cluster to test the probe itself: a plain TCP listener
stands in for a running node's port. Marked ``integration``; run with
``make test-integration``.
"""

import socket
from collections.abc import Iterator

import pytest

from swimcluster.cardano import CardanoNode
from swimcluster.cardano_probe import tcp_probe


@pytest.fixture
def listening_port() -> Iterator[int]:
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    yield server.getsockname()[1]
    server.close()


@pytest.mark.integration
class TestTcpProbe:
    def test_a_listening_port_reads_as_up(self, listening_port: int) -> None:
        node = CardanoNode(name="bft1", host="127.0.0.1", n2n_port=listening_port)
        assert tcp_probe(node) is True

    def test_a_closed_port_reads_as_down(self) -> None:
        # Bind and immediately close to obtain a port nothing is listening on.
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.bind(("127.0.0.1", 0))
        closed_port = sock.getsockname()[1]
        sock.close()

        node = CardanoNode(name="bft1", host="127.0.0.1", n2n_port=closed_port)
        assert tcp_probe(node) is False
