"""Tests for the Cardano adapter (chapter 09).

Two halves: parsing a cardonnay state directory into nodes, and driving the
failure detector from a fake liveness prober so a node that goes down is
suspected and then declared dead, and one that comes back recovers.
"""

from pathlib import Path

import pytest

from swimcluster.cardano import (
    CardanoMonitor,
    CardanoNode,
    _NullTransport,
    discover,
    parse_node_spec,
    parse_nodes_file,
)
from swimcluster.clock import FakeClock
from swimcluster.health import NodeMetrics
from swimcluster.membership import MemberState
from swimcluster.messages import Ping


def _write_node(state_dir: Path, name: str, host: str, port: int, prometheus: int | None) -> None:
    prom_line = f'    "PrometheusSimple {host} {prometheus}",\n' if prometheus is not None else ""
    (state_dir / f"config-{name}.json").write_text("{\n" + prom_line + '    "hasEKG": 12345\n}\n')
    (state_dir / f"cardano-node-{name}").write_text(
        "#!/usr/bin/env bash\n"
        "exec cardano-node run \\\n"
        f"  --host-addr {host} \\\n"
        f"  --port {port} \\\n"
        f"  --socket-path ../{name}.socket\n"
    )


class TestDiscover:
    def test_reads_nodes_from_a_state_directory(self, tmp_path: Path) -> None:
        _write_node(tmp_path, "bft1", "127.0.0.1", 23000, 23002)
        _write_node(tmp_path, "pool1", "127.0.0.1", 23005, 23007)

        nodes = discover(tmp_path)

        assert [n.name for n in nodes] == ["bft1", "pool1"]
        bft1 = nodes[0]
        assert bft1.host == "127.0.0.1"
        assert bft1.n2n_port == 23000
        assert bft1.prometheus_port == 23002
        assert bft1.address == ("127.0.0.1", 23000)

    def test_a_config_without_a_run_script_is_skipped(self, tmp_path: Path) -> None:
        (tmp_path / "config-ghost.json").write_text("{}\n")
        assert discover(tmp_path) == []

    def test_a_missing_prometheus_line_gives_none(self, tmp_path: Path) -> None:
        _write_node(tmp_path, "bft1", "127.0.0.1", 23000, prometheus=None)
        assert discover(tmp_path)[0].prometheus_port is None

    def test_a_missing_directory_is_an_error(self, tmp_path: Path) -> None:
        with pytest.raises(FileNotFoundError, match="state directory"):
            discover(tmp_path / "nope")

    def test_a_run_script_without_a_port_is_skipped(self, tmp_path: Path) -> None:
        (tmp_path / "config-broken.json").write_text("{}\n")
        (tmp_path / "cardano-node-broken").write_text("#!/usr/bin/env bash\necho hi\n")
        assert discover(tmp_path) == []


class TestNodeSpecs:
    def test_full_spec_with_prometheus(self) -> None:
        node = parse_node_spec("relay1=10.0.0.5:3001:12798")
        assert node == CardanoNode(
            name="relay1", host="10.0.0.5", n2n_port=3001, prometheus_port=12798
        )

    def test_spec_without_prometheus(self) -> None:
        node = parse_node_spec("relay2=example.com:3001")
        assert node.host == "example.com"
        assert node.n2n_port == 3001
        assert node.prometheus_port is None

    def test_missing_equals_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="name=host:port"):
            parse_node_spec("10.0.0.5:3001")

    def test_empty_name_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="name=host:port"):
            parse_node_spec("=10.0.0.5:3001")

    def test_missing_host_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="missing a host"):
            parse_node_spec("r=:3001")

    def test_wrong_shape_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="host:port"):
            parse_node_spec("r=justhost")

    def test_non_numeric_port_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="port must be a number"):
            parse_node_spec("r=host:notaport")

    def test_file_parses_specs_and_skips_blanks_and_comments(self) -> None:
        text = "# relays\nbft1=127.0.0.1:3000:12798\n\n  # a comment\npool1=127.0.0.1:3001\n"
        nodes = parse_nodes_file(text)
        assert [n.name for n in nodes] == ["bft1", "pool1"]
        assert nodes[1].prometheus_port is None


BFT1 = CardanoNode(name="bft1", host="127.0.0.1", n2n_port=23000, prometheus_port=23002)
POOL1 = CardanoNode(name="pool1", host="127.0.0.1", n2n_port=23005, prometheus_port=23007)


def _state(monitor: CardanoMonitor, name: str) -> MemberState:
    for member in monitor.members():
        if monitor.name_of(member.address) == name:
            return member.state
    raise AssertionError(f"{name} not found in monitor")


class TestMonitor:
    def test_all_nodes_up_are_alive(self) -> None:
        monitor = CardanoMonitor([BFT1, POOL1], lambda _node: True, FakeClock())
        monitor.poll()
        assert _state(monitor, "bft1") == MemberState.ALIVE
        assert _state(monitor, "pool1") == MemberState.ALIVE

    def test_the_observer_is_hidden_from_the_view(self) -> None:
        monitor = CardanoMonitor([BFT1], lambda _node: True, FakeClock())
        monitor.poll()
        assert len(monitor.members()) == 1  # just bft1, not the observer

    def test_a_down_node_is_suspected_then_declared_dead(self) -> None:
        up = {"bft1": True, "pool1": True}
        clock = FakeClock()
        monitor = CardanoMonitor(
            [BFT1, POOL1],
            lambda node: up[node.name],
            clock,
            suspicion_timeout=3.0,
        )
        monitor.poll()  # both alive

        up["pool1"] = False
        monitor.poll()
        assert _state(monitor, "pool1") == MemberState.SUSPECT

        clock.advance(3.0)
        monitor.poll()  # still down, past the suspicion window
        assert _state(monitor, "pool1") == MemberState.DEAD

    def test_a_node_down_from_the_start_is_still_shown_and_dies(self) -> None:
        # A configured node that has never been reachable (e.g. a remote relay
        # that is down) must appear in the view, not silently vanish.
        clock = FakeClock()
        monitor = CardanoMonitor([POOL1], lambda _node: False, clock, suspicion_timeout=2.0)

        monitor.poll()
        assert _state(monitor, "pool1") == MemberState.SUSPECT

        clock.advance(2.0)
        monitor.poll()
        assert _state(monitor, "pool1") == MemberState.DEAD

    def test_a_recovered_node_comes_back_alive(self) -> None:
        up = {"pool1": True}
        clock = FakeClock()
        monitor = CardanoMonitor([POOL1], lambda node: up[node.name], clock, suspicion_timeout=1.0)
        monitor.poll()

        up["pool1"] = False
        monitor.poll()
        clock.advance(1.0)
        monitor.poll()
        assert _state(monitor, "pool1") == MemberState.DEAD

        up["pool1"] = True
        monitor.poll()
        assert _state(monitor, "pool1") == MemberState.ALIVE

    def test_snapshot_polls_and_hides_the_observer(self) -> None:
        monitor = CardanoMonitor([BFT1], lambda _node: True, FakeClock())
        snap = monitor.snapshot()
        assert len(snap) == 1
        assert monitor.name_of(snap[0].address) == "bft1"

    def test_name_of_falls_back_for_unknown_addresses(self) -> None:
        monitor = CardanoMonitor([BFT1], lambda _node: True, FakeClock())
        assert monitor.name_of(("10.9.9.9", 1234)) == "10.9.9.9:1234"


class TestMetrics:
    def test_metrics_are_collected_when_a_reader_is_given(self) -> None:
        clock = FakeClock()
        reader = lambda _node: NodeMetrics(block_no=100, peers=3, mempool_txs=2)  # noqa: E731
        monitor = CardanoMonitor([POOL1], lambda _node: True, clock, metrics_reader=reader)
        monitor.poll()
        stats = monitor.stats_of(POOL1.address)
        assert stats is not None
        assert stats.block_no == 100
        assert stats.peers == 3
        assert stats.mempool_txs == 2

    def test_metrics_are_dropped_when_a_node_goes_down(self) -> None:
        up = {"pool1": True}
        reader = lambda _node: NodeMetrics(block_no=100)  # noqa: E731
        monitor = CardanoMonitor(
            [POOL1], lambda node: up[node.name], FakeClock(), metrics_reader=reader
        )
        monitor.poll()
        assert monitor.stats_of(POOL1.address) is not None

        up["pool1"] = False
        monitor.poll()
        assert monitor.stats_of(POOL1.address) is None

    def test_without_a_reader_there_are_no_stats(self) -> None:
        monitor = CardanoMonitor([POOL1], lambda _node: True, FakeClock())
        monitor.poll()
        assert monitor.stats_of(POOL1.address) is None


class TestNullTransport:
    def test_send_is_a_no_op(self) -> None:
        # The monitor never sends, but the detector requires a transport. This
        # just has to run without doing or raising anything.
        _NullTransport().send(("10.0.0.1", 1), Ping(seq=1, source=("x", 2)))
