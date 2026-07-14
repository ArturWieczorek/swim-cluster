"""The command-line entry point: ``swim-cluster monitor``.

This ties the whole project together. It discovers a running local Cardano
testnet, builds a `CardanoMonitor` that health-checks it with the real TCP probe
and a real clock, and then shows the result live, either in the terminal or in a
browser.

It is pure wiring: parse arguments, assemble the pieces built in earlier
chapters, and hand off to the terminal loop or the web server. Both of those, and
this dispatcher, touch the outside world, so the module is excluded from the
coverage gate. Its argument parser is still checked for correctness by a test.
"""

import argparse
import getpass
from pathlib import Path

from swimcluster import web
from swimcluster.cardano import (
    CardanoMonitor,
    CardanoNode,
    discover,
    parse_node_spec,
    parse_nodes_file,
)
from swimcluster.cardano_probe import node_metrics, tcp_probe
from swimcluster.clock import MonotonicClock
from swimcluster.tui import run as run_terminal


def _default_state_dir() -> str:
    # Not a temp file we create; this is cardonnay's fixed cluster state path.
    return f"/var/tmp/cardonnay-of-{getpass.getuser()}/state-cluster0"  # noqa: S108


def build_parser() -> argparse.ArgumentParser:
    """The command-line argument parser (kept separate so it can be tested)."""
    parser = argparse.ArgumentParser(
        prog="swim-cluster",
        description="Watch a local Cardano testnet with a SWIM-style failure detector.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    monitor = sub.add_parser("monitor", help="watch a running local or remote Cardano cluster")
    monitor.add_argument(
        "--state-dir",
        default=_default_state_dir(),
        help="cardonnay cluster state directory to discover nodes from (default: %(default)s)",
    )
    monitor.add_argument(
        "--node",
        action="append",
        metavar="NAME=HOST:PORT[:PROMPORT]",
        help="watch a specific node instead of discovering; repeatable (e.g. preprod relays)",
    )
    monitor.add_argument(
        "--nodes-file",
        metavar="PATH",
        help="file of node specs, one 'name=host:port[:promport]' per line",
    )
    monitor.add_argument(
        "--interval", type=float, default=1.0, help="seconds between health checks"
    )
    monitor.add_argument(
        "--suspicion-timeout",
        type=float,
        default=3.0,
        help="seconds a node stays SUSPECT before being declared DEAD",
    )
    monitor.add_argument(
        "--stall-after",
        type=float,
        default=30.0,
        help="seconds a reachable node's block height may stay frozen before it is flagged STALLED",
    )
    monitor.add_argument(
        "--no-metrics",
        action="store_true",
        help="skip scraping Prometheus metrics (block height, peers, mempool)",
    )
    monitor.add_argument(
        "--web", action="store_true", help="serve a browser dashboard instead of the terminal view"
    )
    monitor.add_argument(
        "--web-host",
        default="127.0.0.1",
        help="web view bind host (default loopback; a non-loopback host exposes the "
        "unauthenticated dashboard on the network)",
    )
    monitor.add_argument("--web-port", type=int, default=8099, help="web view port")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Program entry point. Returns a process exit code."""
    args = build_parser().parse_args(argv)
    if args.command == "monitor":
        return _monitor(args)
    return 1  # argparse enforces a command, so this is unreachable in practice


def _resolve_nodes(args: argparse.Namespace) -> list[CardanoNode]:
    """Build the node list from explicit specs if given, else discover locally."""
    explicit: list[CardanoNode] = []
    if args.nodes_file:
        explicit.extend(parse_nodes_file(Path(args.nodes_file).read_text()))
    if args.node:
        explicit.extend(parse_node_spec(spec) for spec in args.node)
    if explicit:
        return explicit
    return discover(Path(args.state_dir))


def _monitor(args: argparse.Namespace) -> int:
    try:
        nodes = _resolve_nodes(args)
    except (ValueError, FileNotFoundError, OSError) as error:
        print(f"Could not determine which nodes to watch: {error}")
        return 1
    if not nodes:
        print(f"No cardano-node processes found in {args.state_dir}.")
        print("Is a cardonnay local_fast testnet running? Try: cardonnay create -t local_fast")
        print("Or point at specific nodes with --node NAME=HOST:PORT[:PROMPORT].")
        return 1

    print(f"Watching {len(nodes)} nodes: {', '.join(n.name for n in nodes)}")
    monitor = CardanoMonitor(
        nodes,
        tcp_probe,
        MonotonicClock(),
        suspicion_timeout=args.suspicion_timeout,
        metrics_reader=None if args.no_metrics else node_metrics,
        stall_after=args.stall_after,
    )
    if args.web:
        web.run(
            monitor.snapshot,
            monitor.name_of,
            stats_of=monitor.stats_of,
            host=args.web_host,
            port=args.web_port,
            interval=args.interval,
        )
    else:
        run_terminal(
            monitor,
            title="Cardano cluster (SWIM monitor)",
            interval=args.interval,
            name_of=monitor.name_of,
            stats_of=monitor.stats_of,
        )
    return 0
