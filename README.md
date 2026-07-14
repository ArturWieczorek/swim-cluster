# swim-cluster

[![CI](https://github.com/ArturWieczorek/swim-cluster/actions/workflows/ci.yml/badge.svg)](https://github.com/ArturWieczorek/swim-cluster/actions/workflows/ci.yml)

Cluster membership and failure detection, done seriously - then pointed at a real
Cardano cluster.

A group of machines that work together needs to agree, constantly, on one
deceptively hard question: **who is still alive?** Nodes crash, networks drop
packets, and - the genuinely hard part - a node that is merely slow looks exactly
like one that has died. Decide too quickly and you evict healthy nodes; decide too
slowly and you keep sending work to a corpse. **SWIM** is a well-known protocol
that answers this at scale, cheaply, and with no central coordinator. This project
builds SWIM from scratch, gives it a live terminal and web visualization, and then
aims the failure detector at a **real local Cardano testnet** so it is watching
actual `cardano-node` processes instead of pretend ones.

It is standard-library only (no runtime dependencies), it works against a local
cardonnay cluster or against remote relays, and - because it was built as a
step-by-step, test-driven **course** - you can also read it chapter by chapter.

If you just want to run it, jump to [Getting started](#getting-started-from-zero).
For a map of the moving parts, see [How it works](#how-it-works-the-architecture).
For the lesson plan, see [The course](#the-course).

## What it looks like

Point it at a running cluster and you get a live view of every node's health. In
the terminal:

```
Cardano cluster (SWIM monitor)
==============================

  bft1   ALIVE    inc 0  epoch 12  block 1285  peers 3  mempool 0
  pool1  ALIVE    inc 0  epoch 12  block 1285  peers 3  mempool 0
  pool2  SUSPECT  inc 0  epoch 12  block 1285  peers 3  mempool 0
  pool3  ALIVE    inc 0  epoch 12  block 1287  peers 3  mempool 0

  3 alive, 1 suspect, 0 dead, 0 left

recent:
  pool2 suspected (inc 0)
```

Or in a browser (`--web`): the same nodes as cards, coloured green / yellow / red,
with a live "connected" indicator, per-node metrics, and a rolling event log, all
streamed over Server-Sent Events from a single self-contained page.

The point of the whole thing, live against a real four-node testnet (suspicion
timeout set to 2 seconds):

```
PHASE 1: all nodes healthy
[healthy] bft1=alive pool1=alive pool2=alive pool3=alive

PHASE 2: stop pool2  -> expect SUSPECT then DEAD
[ t=0.0s] bft1=alive pool1=alive pool2=suspect pool3=alive
[ t=1.5s] bft1=alive pool1=alive pool2=suspect pool3=alive
[ t=2.0s] bft1=alive pool1=alive pool2=dead    pool3=alive

PHASE 3: restart pool2 -> expect recovered (ALIVE)
[ t=0.0s] bft1=alive pool1=alive pool2=alive   pool3=alive
pool2 recovered.
```

The detector notices the stopped node within one poll (SUSPECT), holds it through
the suspicion window, then declares it DEAD; on restart it is revived at a higher
incarnation and returns to ALIVE.

## What you can use it for

Beyond learning the protocol, a small, dependency-free cluster monitor earns its
keep around **local clusters and test suites** - the kind
[cardano-node-tests](https://github.com/IntersectMBO/cardano-node-tests) runs on
magic `42` with [cardonnay](https://github.com/mkoura/cardonnay):

- **A human view of cluster health while debugging.** When a test pauses or a
  cluster misbehaves, point the monitor at it and watch, in one screen, which nodes
  are up, which are suspected, and which have died - friendlier than polling
  `cardano-cli` or grepping logs, and it shows recoveries as they happen.
- **Catching "up but not making progress".** Liveness (a port that answers) is a
  low bar. This monitor reads each node's block height and flags a reachable node
  whose height has frozen as **STALLED** - a node that is technically alive but
  stuck, which a simple ping check misses entirely.
- **Watching preprod or remote relays.** The engine is network-agnostic; name any
  nodes with `--node name=host:port` (or a file) and it watches them the same way
  it watches the local cluster.
- **Teaching distributed systems.** Failure detection, weak consistency, gossip,
  suspicion, and network partitions are the vocabulary of every real distributed
  system; here they are small enough to read and watch.

**Honest scope.** It is a **read-only observer**: it never writes to or controls
the nodes. And Cardano nodes do **not** run SWIM - they use their own peer-to-peer
stack. This monitor reuses SWIM's failure-detection *state machine*, fed by real
observations, over a Cardano cluster; it is not part of Cardano's networking.
[Chapter 11](chapters/11-design-and-tradeoffs/) is explicit about the boundary and
what transfers.

## What it is (in one picture)

```
   many nodes, one question: "who is still alive right now?"

        node A ------- node B                each node runs the same loop:
          |    \      /    |
          |     \    /     |                 every period (say 1 second):
          |      \  /      |                   1. pick one member at random
        node D ------- node C                   2. ping it, wait for an ack
                                                 3. no ack? ask k others to
   SWIM keeps every node's list of members         ping it for you (indirect)
   loosely in sync by gossiping small updates      4. still nothing? mark it
   piggybacked on those same pings.                    SUSPECT, then DEAD
                                                 5. piggyback recent news on
   No central server. No node knows the whole        every ping and ack
   truth at once. It is good enough, fast,          (this is the anti-entropy
   and it scales.                                    gossip that spreads state)
```

The first half of the course builds that loop as pure, deterministic logic, driven
by a fake clock and a fake network so every rule is pinned by a test. The second
half puts it on real UDP sockets, draws it live, and hooks it up to a Cardano
cluster.

## The protocol at a glance

Every member is in one of a few states, and each carries an **incarnation
number**, a version only its owner may raise. That number is how a node defends
itself: if it hears a rumor that it is suspected, it re-announces itself with a
higher incarnation, and the higher number wins everywhere.

```
   ALIVE  --- suspected by a peer --->  SUSPECT  --- timeout --->  DEAD
     ^                                     |
     |         refute: bump my             |
     +----- incarnation, I am alive -------+
```

SUSPECT is the idea that makes SWIM robust. A missed ack does not mean death; it
means doubt. Doubt is gossiped, a timer runs, and the accused gets a chance to
speak up before anyone writes it off.

## How it works (the architecture)

The guiding principle is a hard split between a **pure, fully tested core** and
**thin I/O shells**. The protocol logic is deterministic and driven by an injected
clock and transport, so it is unit tested to 100 percent coverage with no real
sockets or sleeps. Modules that only touch the outside world are kept thin, listed
in the coverage `omit` list (each with a reason), and exercised by
`integration`-marked tests. `AGENTS.md` is the full orientation; the short map:

**Pure core (under the coverage gate):**

| Module | What it does |
| --- | --- |
| `membership.py` | `Member`, `MemberState`, and the merge rule for two views |
| `clock.py` | injectable `Clock`, `MonotonicClock`, `FakeClock` |
| `messages.py` | `Ping`, `Ack`, `PingReq`, and gossip piggybacking |
| `detector.py` | the failure detector: probe, indirect probe, suspicion timer, refutation, gossip |
| `gossip.py` | the infection-style dissemination buffer |
| `wire.py` | binary encode/decode of messages (rejects malformed input) |
| `events.py`, `dashboard.py` | derive events and render the text frame |
| `health.py` | block-height / peer / mempool metrics and stall detection |
| `report.py` | shape a snapshot into JSON for the web view |
| `cardano.py` | discover a cluster, parse node specs, drive the detector from real observations |

**I/O shells (integration-tested, omitted from the gate):** `udp.py` (real UDP
transport), `agent.py` (the threaded, self-running SWIM node), `tui.py` (the live
terminal loop), `web.py` (the HTTP + SSE server), `cli.py` (the entry point), and
`cardano_probe.py` (real TCP liveness and Prometheus scraping).

The Cardano monitor observes every node directly (a TCP connect for liveness, a
Prometheus scrape for metrics) and feeds those observations into the same
suspicion state machine, so gossip and indirect probes - which exist for a
peer-to-peer world - are simply unused there.

## Getting started from zero

You need **Python 3.12 or newer** and a **running cluster to watch**.

### Quickstart (once installed)

If you have already installed it (Step 1 below), watching a fresh local cluster is
three commands:

```bash
cardonnay create -t local_fast                        # start a local 4-node cluster
cd ~/Projects/swim-cluster && source .venv/bin/activate
swim-cluster monitor --web                            # then open http://127.0.0.1:8099
```

The steps below spell this out from a clean machine.

### Step 1 - get the code and install it

```bash
git clone https://github.com/ArturWieczorek/swim-cluster.git
cd swim-cluster

python3 -m venv .venv
source .venv/bin/activate
make install
```

### Step 2 - have a cluster to watch

The quickest is a local test cluster with
[cardonnay](https://github.com/mkoura/cardonnay), which starts four nodes in
seconds:

```bash
cardonnay create -t local_fast
```

That is all the monitor needs: it auto-discovers the nodes from cardonnay's state
directory. (No local cluster? Point it at remote relays instead - see
[Watching remote nodes](#watching-remote-nodes).)

### Step 3 - watch it

```bash
swim-cluster monitor            # live terminal dashboard
swim-cluster monitor --web      # browser dashboard at http://127.0.0.1:8099
```

Both show every node's state and metrics, updated each interval. Stop a node with
the cluster's supervisor and watch it go SUSPECT then DEAD; restart it and watch it
recover:

```bash
SC=/var/tmp/cardonnay-of-$USER/state-cluster0
"$SC/supervisorctl_local" stop  nodes:pool2
"$SC/supervisorctl_local" start nodes:pool2
```

## A tour (real output)

Discovery and health, live against a local cluster:

```
bft1   alive   block=1285 epoch=12 peers=3 mempool=0 stalled=False
pool1  alive   block=1285 epoch=12 peers=3 mempool=0 stalled=False
pool2  alive   block=1285 epoch=12 peers=3 mempool=0 stalled=False
pool3  alive   block=1287 epoch=12 peers=3 mempool=0 stalled=False
```

`block` is each node's current height (the headline progress metric), `epoch` and
`peers` and `mempool` come straight off the node's Prometheus endpoint, and
`stalled` flags a node whose height has frozen while it is still reachable. These
metrics are published by a cardano-node **by default** - no extra tracer config.

## Watching remote nodes

The monitor is not tied to the local cluster. Name any nodes explicitly and it
watches them the same way (liveness by TCP connect; metrics if you give a
Prometheus port and can reach it):

```bash
# preprod / remote relays, named on the command line:
swim-cluster monitor --node relay1=1.2.3.4:3001:12798 --node relay2=5.6.7.8:3001

# or from a file (one 'name=host:port[:promport]' per line):
swim-cluster monitor --nodes-file relays.txt --web
```

A relay's node-to-node port is public, so liveness works; its Prometheus port is
usually not exposed, so those columns stay blank against real remote nodes. A node
you name that is down from the first check is shown and marched to DEAD rather than
hidden.

## Command-line options

`swim-cluster monitor` takes:

| Flag | Default | What it does |
| --- | --- | --- |
| `--state-dir` | local cardonnay dir | cluster state directory to discover nodes from |
| `--node NAME=HOST:PORT[:PROMPORT]` | - | watch a specific node; repeatable |
| `--nodes-file PATH` | - | a file of node specs, one per line |
| `--interval` | `1.0` | seconds between health checks |
| `--suspicion-timeout` | `3.0` | seconds a node stays SUSPECT before DEAD |
| `--stall-after` | `30.0` | seconds a frozen block height is tolerated before STALLED |
| `--no-metrics` | off | skip the Prometheus scrape (liveness only) |
| `--web` / `--web-host` / `--web-port` | off / `127.0.0.1` / `8099` | serve the browser dashboard |

> The web dashboard has no authentication. It binds loopback by default; a
> non-loopback `--web-host` exposes read-only cluster health on your network, so
> only do that on a trusted one. See [SECURITY.md](SECURITY.md).

## Development

```bash
python3 -m venv .venv
source .venv/bin/activate
make install     # editable install with dev tools
make check       # ruff (lint + format + security), mypy strict, tests - what CI runs
make test-integration   # tests that open real sockets or need a cluster (run locally)
```

`make check` is green at every release. The unit tests are fully offline and
deterministic, at 100 percent coverage on the pure core; the integration tests (a
real UDP round trip, a three-node cluster, a live TCP probe) run locally. CI runs
`make check` on Python 3.12 and 3.13 for every push and pull request.
Contributions are welcome - see [CONTRIBUTING.md](CONTRIBUTING.md).

## The course

The project was built as a test-driven course, one commit per chapter, each tagged
`chNN` with its own write-up in [`chapters/`](chapters/). Reading the chapters in
order (and checking out each tag) turns the git history into the lesson plan.

| Chapter | What you build |
| ------- | -------------- |
| ch00 | Orientation: the scaffold, the tools, a green test |
| ch01 | Members and the membership list |
| ch02 | The failure detector: direct probe |
| ch03 | Indirect probes (ping-req) |
| ch04 | Suspicion and refutation |
| ch05 | Infection-style dissemination (gossip) |
| ch06 | The UDP transport and wire format |
| ch07 | The agent runtime |
| ch08 | Live terminal visualization |
| ch09 | The Cardano cluster adapter |
| ch10 | The cluster monitor CLI and web view |
| ch11 | Design and tradeoffs (and why Cardano does not use SWIM) |
| ch12 | Publish |
| ch13 | Richer node health: block height, epoch, peers, mempool |
| ch14 | Configurable targets: watch preprod or remote relays |

## Where this sits in the real world

The production-grade version of this idea is HashiCorp's
[memberlist](https://github.com/hashicorp/memberlist) and
[Serf](https://github.com/hashicorp/serf), the best-known SWIM implementations.
Cardano's own networking is a different design for a harder, adversarial setting
(a peer-selection governor, root and ledger peers, and the Ouroboros diffusion
layer); chapter 11 explains why membership-tracking SWIM is not what an open
blockchain needs. This project is a teaching-sized take on the protocol, honest
about what transfers to real Cardano infrastructure work and what does not.

## License

[MIT](LICENSE), Artur Wieczorek.
