# Chapter 07 - The agent runtime

> Goal: bring the protocol to life. Wrap the detector, a real socket, and a clock
> into an agent that runs on its own thread: it binds an address, joins a cluster
> through a seed peer, probes and gossips forever, and answers the question "who
> is alive?" from the outside. This is the first time the whole thing actually
> runs.

## From "call me" to "I run"

Every piece so far has been passive. The detector does something only when you
call `tick`, `check`, or `receive`. That was perfect for testing, but a real node
has to drive itself. The `SwimAgent` is the small motor that does it:

- It owns a `UdpTransport` bound to an address, a `MonotonicClock`, a
  `Membership`, and a `FailureDetector`.
- It runs a loop on a background thread that receives messages and, on schedule,
  ticks the detector.
- It exposes `join`, `start`, `stop`, and `snapshot` to the outside world.

Crucially, the agent contains **no protocol logic**. Every decision, whom to
probe, when to suspect, what to gossip, still belongs to the detector we already
built and tested. The agent is just plumbing, which is why (like the socket
transport) it is covered by an integration test rather than the unit gate.

## The loop, and the one threading rule

```
   loop, forever:
     receive a message (block up to `poll` seconds), then drain any others
     feed each message to the detector
     if a protocol period has elapsed: tick the detector
     check the detector (advance timeouts)
     publish a fresh snapshot of the membership list
```

Concurrency is where runtimes go to die, so we adopt one simple rule that avoids
locks almost entirely: **only the loop thread ever touches the detector or the
membership list.** The outside world never reads the live list directly. Instead,
the loop republishes a snapshot each iteration into a single lock-guarded field,
and `snapshot()` returns a copy of that. `join` is called before `start`, while
still single-threaded, so it is safe too. One tiny lock, no shared mutable state,
no races.

Two details the loop gets right:

- **Draining.** After the blocking receive returns a message, the loop keeps
  reading with a zero timeout until the socket is empty, so a burst of traffic
  never makes it fall behind.
- **`poll` shorter than `probe_timeout`.** The loop wakes often enough to service
  an ack before the probe that is waiting for it gives up.

## Joining a cluster

A brand new node knows no one. `join(seed)` bootstraps it: it records the seed as
ALIVE so it starts probing it, and calls the detector's `announce`, which queues
the node's own ALIVE record for gossip. So the very first ping the newcomer sends
carries "I am here", the seed learns of it, and from there ordinary gossip carries
the newcomer's existence to everyone, and everyone else's back to the newcomer.
No central registry, no join broadcast; discovery is just gossip doing its job.

## Test first (red), and why it is an integration test

`tests/test_agent.py` starts three real agents on the loopback interface and
checks the two behaviors that only appear when the whole system runs:

- **Discovery**: start three nodes, have two join the third, and they all
  converge to seeing the same three ALIVE members.
- **Failure**: once converged, stop one node. The survivors probe it, get no
  answer directly or indirectly, suspect it, and after the suspicion window
  declare it DEAD.

These use real threads, real sockets, and real (short) timers, so they are marked
`integration` and run with `make test-integration`. This is the moment the pure
core and the real world finally meet, and it works because each half was solid on
its own.

## Make it pass (green)

`agent.py` is new (and coverage-omitted, like `udp.py`). The detector gains a
small `announce` method, which is unit tested. `pyproject.toml` omits `agent.py`
from the gate.

```bash
make check                 # unit tests, gate at 100 percent
make test-integration      # the three-node cluster
```

Green on both. We have a real, self-running SWIM cluster.

## What we set up in this chapter

- `src/swimcluster/agent.py`: `SwimAgent` (thread, socket, join/start/stop,
  snapshot).
- `detector.py`: the `announce` method for advertising ourselves on join.
- `pyproject.toml`: coverage omit for the agent.
- `tests/test_agent.py` (integration): discovery and failure in a live cluster.

## Glossary

- **Agent / runtime**: the process that runs the protocol loop for one node.
- **Seed**: a known peer used to bootstrap into an existing cluster.
- **Snapshot**: a copy of the membership list, safe to read from another thread.
- **Poll interval**: how often the loop wakes to service the socket.

## Commit and tag

```bash
git add .
git commit -m "feat(ch07): a self-running agent that joins, probes, and gossips"
git tag ch07
```

Next up: [Chapter 08 - Live terminal visualization](../08-live-terminal-visualization/),
where we finally get to watch a cluster: a dashboard that draws every member in
colour and logs the moment each one joins, is suspected, dies, or recovers.
