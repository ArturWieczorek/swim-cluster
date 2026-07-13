# Chapter 05 - Infection-style dissemination (gossip)

> Goal: make the news travel. Until now, a node that suspected a peer kept the
> knowledge to itself. In this chapter every change spreads across the whole
> cluster by riding along on the probe messages we already send, the way an
> infection spreads through contact. No broadcasts, no central log.

## Why not just tell everyone?

The obvious way to share "A is dead" is to send it to every node. But that is
exactly what SWIM refuses to do, because it does not scale: in a cluster of `N`
nodes, every change would cost `N` messages, and a burst of failures would melt
the network. SWIM spends a fixed, tiny amount of bandwidth per node no matter how
large the cluster gets, and dissemination has to respect that budget.

The trick is to notice we are **already sending messages**: a ping and an ack
every period. Those packets have room to spare. So we staple a few recent updates
onto them. A node that receives a ping learns whatever news the pinger attached,
and then attaches that news to its own future pings. The update spreads from node
to node, each infecting a few more, and in about `log(N)` rounds everyone has it.

```
   period 1:   ME knows "SUSPECT A"
               ME pings B, stapling "SUSPECT A"          -> B now knows

   period 2:   ME pings C (staples it)                   -> C now knows
               B  pings D (staples what B learned)       -> D now knows

   period 3:   C pings E, D pings F, ...                 -> the rest learn
```

Each contact roughly doubles the number of informed nodes. That is the
"infection-style" in SWIM's name, and it is why the protocol stays cheap.

## The gossip buffer

`gossip.py` is a small buffer of updates waiting to spread, with two rules:

- **Freshest news only.** If a newer update for the same member arrives (by the
  chapter 01 merge rule), it replaces the old one and its spread count resets to
  zero. Stale updates are dropped the moment they arrive.
- **Spread a bounded number of times, then forget.** Each update is handed out at
  most `multiplier * ceil(log2(N + 1))` times. That log-scaled bound is enough to
  reach everyone with high probability, but it means an update does not circulate
  forever. Updates that have been spread the fewest times go out first, so fresh
  news never waits behind old news.

`take(cluster_size, limit)` is what an outgoing message calls: it returns up to
`limit` updates (least-spread first), bumps their counters, and evicts any that
have now been spread enough.

## Wiring it into the detector

Two changes connect the buffer to the protocol:

- **Every message carries gossip.** `Ping`, `Ack`, and `PingReq` gained a
  `gossip` field, a tuple of member updates. Whenever the detector sends any of
  them, it fills that field with `take(...)`.
- **Every change feeds the buffer, and every received message drains it.** When
  the detector suspects a peer, promotes one to DEAD, learns something via
  `handle_update`, or refutes a rumor about itself, it calls `_disseminate`,
  which adds the change to the buffer. And `receive` now begins by pushing each
  piggybacked update through `handle_update`, so incoming gossip is learned (and,
  because learning is itself a change, re-queued to spread further).

Notice the pleasing symmetry: the very same `handle_update` that powers
refutation and suspicion timers (chapter 04) is the entry point for gossip. News
from a probe, from a peer, or from gossip all flow through one door.

## Test first (red)

`tests/test_gossip.py` pins down the buffer: freshest-per-member, least-spread
first, the per-message limit, and forgetting an update after enough sends
(including that a larger cluster earns more sends).

`tests/test_dissemination.py` pins down the wiring: a suspicion we learn rides
out on our next ping; gossip on an incoming message teaches us about a member we
never probed; and, end to end, one node's probe carries a suspicion to another
node that had never heard of the suspected peer.

```bash
pytest tests/test_gossip.py tests/test_dissemination.py
```

## Make it pass (green)

`gossip.py` is new. `messages.py` gains the `gossip` field on each message.
`detector.py` gains `_gossip_payload`, `_disseminate`, the gossip-draining loop
at the top of `receive`, and `_disseminate` calls at each change.

```bash
make check
```

Green. The protocol is now complete: nodes detect failures, suspect fairly, let
the accused defend themselves, and spread every conclusion to the whole cluster
cheaply. Everything so far is pure, deterministic logic. The next chapter finally
puts it on a real socket.

## What we set up in this chapter

- `src/swimcluster/gossip.py`: the `Gossip` buffer.
- `messages.py`: the `gossip` field on `Ping`, `Ack`, `PingReq`.
- `detector.py`: piggybacking on send, learning on receive, and dissemination of
  every membership change.
- `tests/test_gossip.py`, `tests/test_dissemination.py`.

## Glossary

- **Gossip / anti-entropy / infection-style dissemination**: spreading updates
  node to node, a few at a time, until all converge.
- **Piggybacking**: attaching updates to messages that were being sent anyway.
- **Fan-out / spread count**: how many times an update is retransmitted before
  being forgotten, scaled to `log(N)`.
- **Convergence**: the cluster reaching a shared view after enough rounds.

## Commit and tag

```bash
git add .
git commit -m "feat(ch05): infection-style gossip piggybacked on probe messages"
git tag ch05
```

Next up: [Chapter 06 - The UDP transport and wire format](../06-the-udp-transport-and-wire-format/),
where the messages finally become bytes on a real socket, and the whole pure core
gets to run over an actual network.
