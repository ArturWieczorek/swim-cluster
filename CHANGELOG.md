# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
one git tag per course chapter (`ch00`, `ch01`, ...).

## [0.2.0] - 2026-07-14

### Added

- ch13 - Richer node health: read each node's block height, epoch, active peers,
  and mempool size from Prometheus (`health.NodeMetrics` / `NodeStats` /
  `HealthTracker`, `cardano_probe.node_metrics`), show them in the terminal and
  web views, and flag a reachable node whose block height has frozen as STALLED.
  Layered on top of the untouched SWIM state machine; `--stall-after` /
  `--no-metrics` CLI flags.
- ch14 - Configurable targets: `parse_node_spec` / `parse_nodes_file` and the
  `--node NAME=HOST:PORT[:PROMPORT]` / `--nodes-file` CLI options, so the monitor
  can watch preprod or remote relays instead of only a local cardonnay cluster.
  A configured node that is down from the first check is shown and marched to
  DEAD rather than hidden.
- Web dashboard: a favicon and a green "live" / red "disconnected" status
  indicator.
- Repo: consolidated agent context into a single `AGENTS.md`; added `SECURITY.md`,
  `CONTRIBUTING.md`, `.editorconfig`, a Dependabot config for GitHub Actions, and
  a pull-request template. Packaging metadata (`classifiers`, `[project.urls]`).

### Security

- Escape node-supplied names and addresses in the browser dashboard before
  rendering, closing a DOM-XSS path from an attacker-influenced node name.
- Enabled the ruff `S` (flake8-bandit) security ruleset, with justified,
  documented suppressions for the intended-and-safe cases.
- Documented that a non-loopback `--web-host` exposes the unauthenticated
  dashboard on the network.

## [0.1.0] - 2026-07-13

First release: the complete course, chapters 00 through 12. A full SWIM
implementation with a live terminal and web visualization, and a monitor that
watches a real local Cardano testnet.

### Added

- ch00 - Project scaffold: `pyproject.toml` wiring ruff, mypy (strict), and
  pytest with a 100 percent coverage gate; a `Makefile`; pre-commit hooks; a CI
  workflow; and a single smoke test. The orientation chapter explains the plan.
- ch01 - The membership list: `Member` (address, state, incarnation),
  `MemberState`, and `Membership` with the merge rule that decides whose view
  wins when two nodes disagree.
- ch02 - The direct-probe failure detector: an injectable `Clock`
  (`MonotonicClock`, `FakeClock`), `Ping`/`Ack` messages, a `Transport`
  protocol, and `FailureDetector` that pings one peer per period and marks a
  silent peer SUSPECT. Shared `FakeTransport` test support.
- ch03 - Indirect probes: the `PingReq` message and a two-stage probe timeout,
  so a peer that misses our direct ping is re-probed through `k` relay peers
  before being suspected, cutting false positives.
- ch04 - Suspicion and refutation: a `suspicion_timeout` that promotes an
  unrefuted suspect to DEAD, and `handle_update` / `_maybe_refute` so a node
  raises its incarnation to overrule a false rumor about itself.
- ch05 - Infection-style dissemination: the `Gossip` buffer and a `gossip` field
  on every message, so membership changes piggyback on probes and spread to the
  whole cluster in about log(N) rounds, with no broadcast.
- ch06 - The wire format and UDP transport: `wire.encode`/`wire.decode` (a
  compact, big-endian binary format that rejects malformed packets) and
  `UdpTransport`, with round-trip unit tests and socket integration tests.
- ch07 - The agent runtime: `SwimAgent` binds a socket and drives the detector on
  a background thread, with `join` (via a seed) bootstrapping discovery through
  gossip. A three-node integration test shows discovery and failure detection.
- ch08 - Live terminal visualization: `events.diff` derives join/suspect/recover/
  die/leave events from consecutive snapshots, `Dashboard` renders a coloured
  member table plus an event log, and `tui.run` drives the live redraw loop.
- ch09 - The Cardano cluster adapter: `discover` reads a cardonnay state
  directory into `CardanoNode`s, and `CardanoMonitor` drives the detector's
  suspicion state machine from real TCP liveness checks (`cardano_probe`). New
  `report_reachable` / `report_unreachable` detector methods.
- ch10 - The monitor CLI and web view: `swim-cluster monitor` discovers a live
  testnet and shows it in the terminal or, with `--web`, a self-contained
  Server-Sent-Events browser dashboard (`web.py`, `web/index.html`). Pure record
  shaping in `report.py`.
- ch11 - Design and tradeoffs (documentation): what SWIM guarantees and does
  not, the accuracy-versus-speed knobs, and why Cardano uses its own P2P stack
  (peer-selection governor, ledger peers, Ouroboros diffusion) rather than SWIM.
- ch12 - Publish: the CHANGELOG cut as release 0.1.0, the progress checklist
  complete, and CI green on Python 3.12 and 3.13 with the 100 percent coverage
  gate on the deterministic core.
