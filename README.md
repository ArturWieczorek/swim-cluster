# swim-cluster

[![CI](https://github.com/ArturWieczorek/swim-cluster/actions/workflows/ci.yml/badge.svg)](https://github.com/ArturWieczorek/swim-cluster/actions/workflows/ci.yml)

Cluster membership and failure detection, from scratch and done properly, then
pointed at a real Cardano testnet.

A group of machines that work together needs to agree on one deceptively hard
question: who is still here? Nodes crash, networks drop packets, and a machine
that is merely slow looks exactly like one that has died. **SWIM** is a well
known protocol that answers this question at scale, cheaply, and without a
central coordinator. This project builds SWIM one test at a time, gives it a
live visualization so you can watch members join, get suspected, fail, and
recover, and then aims it at a **real local Cardano cluster** so the failure
detector is watching actual `cardano-node` processes instead of pretend ones.

It is also a step-by-step, test-driven **course**. Every chapter is a git tag
(`ch00`, `ch01`, ...) and has its own `README.md` under [`chapters/`](chapters/).
If you read the chapters in order and check out each tag, the git history itself
becomes the lesson plan.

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

The first half of the course builds that loop as pure, deterministic logic,
driven by a fake clock and a fake network so every rule is pinned by a test. The
second half puts it on real UDP sockets, draws it live in your terminal and a
browser, and finally hooks it up to a Cardano testnet.

## The two halves

**The protocol (chapters 1 to 8).** A membership list with states and version
numbers; a failure detector that probes one peer per round; indirect probes that
route around a single bad link; a suspicion timer so a slow node is not
instantly declared dead; and infection-style gossip that spreads every change by
piggybacking it on the probes. Then a real UDP transport and a running agent,
and a live terminal dashboard.

**The Cardano cluster monitor (chapters 9 to 10).** Instead of twenty fake
nodes, we discover a real local Cardano testnet started with
[cardonnay](https://pypi.org/project/cardonnay/): four `cardano-node` processes
(`bft1`, `pool1`, `pool2`, `pool3`). We read the real peer topology, probe each
node's liveness, feed those observations into the same SWIM failure detector, and
visualize the cluster's health in the terminal and in a single self-contained web
page. Kill a node and watch it go SUSPECT then DEAD; restart it and watch it
rejoin.

## Is this how Cardano actually works?

Not exactly, and the course is honest about that (see chapter 11). Cardano nodes
do not run SWIM. They use their own peer-to-peer stack: a peer-selection
governor, root and ledger peers, and the Ouroboros diffusion layer for
propagating blocks and transactions. What transfers, and what this project
demonstrates, is the shared vocabulary of real distributed systems: gossip,
failure detection, weak consistency, anti-entropy, and network partitions. The
Cardano cluster is simply the most honest test subject available on your own
machine: real processes, real sockets, real failures.

## Live demo

Watching a real four-node local testnet with `swim-cluster monitor`, then
stopping `pool2` and restarting it (suspicion timeout set to 2 seconds):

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

The failure detector notices the stopped node within one poll (SUSPECT), holds it
through the suspicion window, then declares it DEAD; on restart it is revived at a
higher incarnation and returns to ALIVE.

## The protocol at a glance

Every member is in one of a few states, and each carries an **incarnation
number**, a version that only its owner may increase. That number is how a node
defends itself: if it hears a rumor that it is suspected, it re-announces itself
with a higher incarnation, and the higher number wins everywhere.

```
   ALIVE  --- suspected by a peer --->  SUSPECT  --- timeout --->  DEAD
     ^                                     |
     |         refute: bump my             |
     +----- incarnation, I am alive -------+
```

SUSPECT is the idea that makes SWIM robust. A missed ack does not mean death; it
means doubt. Doubt is gossiped, a timer runs, and the accused gets a chance to
speak up before anyone writes it off.

## Getting the tools

You need Python 3.12 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
make install        # installs the package plus dev tools (pytest, ruff, mypy)
make check          # lint, type check, and tests, all green
```

## The course

Read the chapters in order. Each one is a folder under [`chapters/`](chapters/)
and a matching git tag.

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
| ch11 | Design and tradeoffs |
| ch12 | Publish |
| ch13 | Richer node health: block height, peers, mempool |
| ch14 | Configurable targets: watch preprod or remote relays |

## License

[MIT](LICENSE), Artur Wieczorek.
