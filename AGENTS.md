# AGENTS.md

The single source of context for any agent (or human) working in this repository.
If you read one file first, read this one.

## What this is

`swim-cluster` is a from-scratch implementation of the **SWIM** cluster-membership
and failure-detection protocol, with a live terminal and web visualization, and a
monitor that points the failure detector at a real local Cardano testnet.

It is also a **test-driven teaching course**. The git history is the lesson plan:
each chapter is one commit tagged `chNN` with a matching `chapters/NN-*/README.md`.
Read the chapters in order to understand the code.

## Ground rules (do not break these)

- **Test-driven.** Write or update the failing test first, then the code.
- **Green before moving on.** Every change must leave `make check` (lint, type
  check, unit tests) passing, with the coverage gate at 100 percent on the
  deterministic core.
- **One chapter per commit, tagged `chNN`.** Do not squash chapters. Small,
  focused follow-up commits after a chapter are fine (they are not tagged).
- **Standard library only.** No runtime dependencies. A membership protocol is
  small messages on a socket; `socket`, `struct`, `threading`, and `http.server`
  are all we need. Dev tools (ruff, mypy, pytest, pre-commit) are the only extras.
- **Plain ASCII only. No em dashes anywhere** (prose, comments, commit messages);
  use " - " or a comma. No `Co-Authored-By` trailers and no AI personas in commits
  or docs. Author is Artur Wieczorek.
- **Type hints everywhere**, mypy strict. Google-style docstrings on public
  functions, classes, and modules.

## Setup and commands

```bash
python3 -m venv .venv && source .venv/bin/activate
make install            # editable install with dev tools
make fmt                # ruff format
make lint               # ruff check --fix
make type               # mypy (strict)
make test               # pytest, unit tests only, with the 100% coverage gate
make test-integration   # tests that open real sockets or need a cluster
make check              # lint + type + unit tests, exactly what CI runs
```

Python 3.12+ required. CI runs `make check` on 3.12 and 3.13 for every push to
`main` and every pull request.

## Architecture and orientation

The guiding principle is a hard split between a **pure, fully-tested core** and
**thin I/O shells**:

- The protocol logic is deterministic and driven by an injected clock and
  transport, so it is unit tested to 100 percent coverage with no real sockets or
  sleeps.
- Modules that only touch the outside world (real sockets, threads, an HTTP
  server, a live cluster) are kept deliberately thin and are listed in
  `[tool.coverage.run] omit` in `pyproject.toml`, each with a comment saying why.
  They are exercised by `integration`-marked tests instead. This is intentional,
  not a coverage gap.

### Module map (`src/swimcluster/`)

Pure core (under the coverage gate):

- `membership.py` - `Member`, `MemberState`, `Membership`, and the merge rule.
- `clock.py` - `Clock` protocol, `MonotonicClock`, `FakeClock`.
- `messages.py` - `Ping`, `Ack`, `PingReq`, and gossip piggybacking.
- `transport.py` - the `Transport` protocol.
- `detector.py` - `FailureDetector`: probe, indirect probe, suspicion timer,
  incarnation refutation, gossip. The heart of the project.
- `gossip.py` - the infection-style dissemination buffer.
- `wire.py` - binary encode/decode of messages (rejects malformed input).
- `events.py`, `dashboard.py` - deriving events and rendering the text frame.
- `health.py` - `NodeMetrics`, `NodeStats`, `HealthTracker` (block-height stall
  detection).
- `report.py` - shaping snapshots into JSON records for the web view.
- `cardano.py` - `discover`, `parse_node_spec`, `parse_nodes_file`,
  `CardanoMonitor` (drives the detector from real observations).

I/O shells (omitted from the gate, integration-tested):

- `udp.py` - real UDP transport.
- `agent.py` - the threaded, self-running SWIM node.
- `tui.py` - the live terminal redraw loop.
- `web.py` - the HTTP + Server-Sent-Events server (page in `web/index.html`).
- `cli.py` - the `swim-cluster` command-line entry point.
- `cardano_probe.py` - real TCP liveness and Prometheus metric scraping.

### Layout

- `src/swimcluster/` - the package, roughly one module per chapter.
- `tests/` - one test module per source module; shared fakes in `tests/support.py`.
- `chapters/` - the written course, one folder per chapter.
- `web/` - the self-contained browser dashboard.

## Running the tool

```bash
# Watch a local cardonnay testnet (auto-discovered):
swim-cluster monitor                 # terminal
swim-cluster monitor --web           # browser at http://127.0.0.1:8099

# Watch specific / remote nodes (e.g. preprod relays):
swim-cluster monitor --node relay1=1.2.3.4:3001:12798 --node relay2=host:3001
swim-cluster monitor --nodes-file relays.txt --web

# Useful flags: --interval, --suspicion-timeout, --stall-after, --no-metrics.
```

The Cardano monitor reuses SWIM's failure-detection *state machine* (ALIVE,
timed SUSPECT, DEAD, recovery) fed by real TCP liveness checks; it does not speak
SWIM to the nodes. Chapter 11 explains why Cardano uses its own P2P stack and what
transfers. The monitor is a read-only observer: it never writes to the cluster.

## When adding a feature

Keep the split intact. New protocol logic goes in a pure, tested module. New I/O
goes in a thin shell that is added to the coverage omit list with a reason.
Prefer adding a new chapter (`chapters/NN-*/README.md` + one commit + tag) for a
self-contained feature; update `PROGRESS.md`, `CHANGELOG.md`, and the chapter
table in `README.md`.
