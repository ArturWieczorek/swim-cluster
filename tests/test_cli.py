"""Tests for the command-line argument parser (chapter 10).

The CLI itself is wiring and runs servers, so it is not under the coverage gate,
but the parser is pure and worth pinning down.
"""

import pytest

from swimcluster.cli import build_parser


def test_monitor_has_sensible_defaults() -> None:
    args = build_parser().parse_args(["monitor"])
    assert args.command == "monitor"
    assert args.interval == 1.0
    assert args.suspicion_timeout == 3.0
    assert args.web is False
    assert args.web_port == 8099
    assert "state-cluster0" in args.state_dir


def test_monitor_flags_are_parsed() -> None:
    args = build_parser().parse_args(
        ["monitor", "--web", "--web-port", "9000", "--interval", "0.5", "--state-dir", "/tmp/x"]
    )
    assert args.web is True
    assert args.web_port == 9000
    assert args.interval == 0.5
    assert args.state_dir == "/tmp/x"


def test_explicit_nodes_are_collected() -> None:
    args = build_parser().parse_args(
        ["monitor", "--node", "bft1=1.2.3.4:3001", "--node", "relay=host:3001:12798"]
    )
    assert args.node == ["bft1=1.2.3.4:3001", "relay=host:3001:12798"]


def test_a_nodes_file_can_be_given() -> None:
    args = build_parser().parse_args(["monitor", "--nodes-file", "relays.txt"])
    assert args.nodes_file == "relays.txt"


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args([])
