"""Integration tests for the running agent (chapter 07).

These start real agents on the loopback interface, each with its own thread and
UDP socket, and check the behaviors that only emerge when the whole thing runs:
nodes discover each other, and a node that is stopped is eventually declared
DEAD by the survivors. Marked ``integration``; run with ``make test-integration``.
"""

import time
from collections.abc import Callable, Iterator

import pytest

from swimcluster.agent import SwimAgent
from swimcluster.membership import Address, MemberState

LOOPBACK = "127.0.0.1"

# Fast timing so the tests finish quickly but still exercise real timers. Note
# poll < probe_timeout, so the loop services acks well within a probe window.
TIMING = {"period": 0.08, "probe_timeout": 0.04, "suspicion_timeout": 0.4, "poll": 0.02}


def _alive_addresses(agent: SwimAgent) -> set[Address]:
    return {m.address for m in agent.snapshot() if m.state == MemberState.ALIVE}


def _state_of(agent: SwimAgent, address: Address) -> MemberState | None:
    for member in agent.snapshot():
        if member.address == address:
            return member.state
    return None


def _wait_until(predicate: Callable[[], bool], timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def cluster() -> Iterator[list[SwimAgent]]:
    agents = [SwimAgent((LOOPBACK, 0), **TIMING) for _ in range(3)]
    yield agents
    for agent in agents:
        agent.stop()


@pytest.mark.integration
class TestRunningCluster:
    def test_nodes_discover_each_other(self, cluster: list[SwimAgent]) -> None:
        a, b, c = cluster
        b.join(a.address)
        c.join(a.address)
        for agent in cluster:
            agent.start()

        everyone = {a.address, b.address, c.address}
        converged = _wait_until(
            lambda: all(_alive_addresses(agent) == everyone for agent in cluster)
        )
        assert converged, [(_alive_addresses(agent)) for agent in cluster]

    def test_a_stopped_node_is_declared_dead(self, cluster: list[SwimAgent]) -> None:
        a, b, c = cluster
        b.join(a.address)
        c.join(a.address)
        for agent in cluster:
            agent.start()

        everyone = {a.address, b.address, c.address}
        assert _wait_until(lambda: all(_alive_addresses(agent) == everyone for agent in cluster))

        # Kill c. The survivors should notice and, after the suspicion window,
        # mark it DEAD.
        c.stop()
        assert _wait_until(
            lambda: (
                _state_of(a, c.address) == MemberState.DEAD
                and _state_of(b, c.address) == MemberState.DEAD
            )
        ), (_state_of(a, c.address), _state_of(b, c.address))
