# Chapter 03 - Indirect probes (ping-req)

> Goal: stop a single dropped packet from condemning a healthy node. When our
> direct ping goes unanswered, ask a few other peers to try reaching the target
> before we suspect it. This is the trick that makes SWIM's failure detection
> both accurate and cheap.

## Why a direct timeout is not enough

In chapter 02, a peer that missed one ping went straight to SUSPECT. That is too
trigger-happy. There are two very different reasons a ping gets no answer:

1. The target really is down.
2. The one network path between you and the target happened to drop a packet,
   or the target was busy for a moment.

From where you sit, these look identical. If you treat every case 2 as a case 1,
you will constantly suspect healthy nodes, and a flood of false alarms is worse
than useless: it churns the whole cluster's membership for no reason.

SWIM's answer is elegant. Before condemning the target, get a second opinion from
peers who reach the network by different paths.

## The ping-req dance

When the direct ping times out, we do not give up and we do not suspect. Instead
we pick `k` other peers at random and send each a `PingReq`: "please ping the
target for me, and if it answers, tell me". Then we wait out the rest of the
period.

```
   ME  --Ping-->  TARGET            (silence: no ack in probe_timeout)

   ME  --PingReq(target)-->  RELAY1 --Ping-->  TARGET
   ME  --PingReq(target)-->  RELAY2 --Ping-->  TARGET
                                        |
                             TARGET --Ack--> RELAYn --Ack(our seq)--> ME

   any relay's ack reaches us  ->  target is ALIVE
   the whole period passes, nobody heard back  ->  target is SUSPECT
```

The target is suspected only if it is unreachable from us **and** from `k`
independent helpers. For a node to be wrongly suspected, several network paths
must fail at once, which is far less likely than one path failing. We buy a big
drop in false positives for the price of a few extra small messages, and only
when something already looked wrong.

## Matching the reply back to the right probe

The subtle part is bookkeeping. When RELAY pings the target on our behalf, that
is a brand new ping with the relay's own sequence number. But the ack the relay
forwards to us must carry **our** probe's sequence number, or we will not know it
answers the probe we are waiting on.

So the `PingReq` carries our probe's `seq`. A relay remembers, for each ping it
sends on someone's behalf, the mapping from its own ping seq back to
`(origin, origin_seq, target)`. When the target acks, the relay forwards an
`Ack` stamped with `origin_seq` to the origin. On our side, an incoming ack that
matches our in-flight probe's seq resolves it, no matter which relay it came
through.

Read `_relay` and `_handle_ack` in `detector.py` together; that pair is the
whole mechanism.

## Two deadlines, one period

The probe now has two moments that matter, both set when the period begins:

- `direct_deadline` (`now + probe_timeout`): give up on the direct ping and fan
  out `PingReq`s.
- `expire` (`now + period`): if still no ack from anyone, suspect the target.

`check()` reads the clock and advances the probe through those two stages. One
special case keeps things sensible: if there are **no** other peers to relay
through (a tiny cluster where the target is the only other node), there is
nothing to wait for, so we suspect at the direct deadline. That is exactly the
behavior chapter 02 relied on, so those tests still pass unchanged.

## Test first (red)

Open `tests/test_indirect.py`. The tests walk the whole dance:

- A direct timeout sends a `PingReq` to `k` other peers (not to the target, not
  to ourselves), each carrying our probe's seq. The target is not yet suspected.
- `k` caps how many helpers we ask.
- A relayed ack for our probe's seq rescues the target: it stays ALIVE even
  though the direct ping was never answered.
- Only when the period runs out with no ack from anyone does the target become
  SUSPECT.
- With no helpers available, a direct timeout suspects at once.
- The relay role: a `PingReq` makes us ping the target, and the target's ack is
  forwarded to the origin with the origin's seq. An ack for nothing we know
  about is ignored.

```bash
pytest tests/test_indirect.py
```

## Make it pass (green)

The changes to `detector.py` are: a second deadline on `_Probe`, a `check()` that
advances through direct then indirect then suspect, `_begin_indirect` to fan out
the requests, and `_relay` plus `_handle_ack` for the helper side. `messages.py`
gains the `PingReq` message.

```bash
make check
```

Green. A healthy node now survives a flaky link, and only a genuinely
unreachable node gets suspected.

## What we set up in this chapter

- `messages.py`: the `PingReq` message.
- `detector.py`: two-stage timeout (`direct_deadline`, `expire`), indirect
  fan-out, and the relay side (`_relay`, `_handle_ack`, `_pick_relays`).
- `tests/test_indirect.py`: the ping-req dance and the relay role.

## Glossary

- **Indirect probe / ping-req**: asking other peers to probe a target for you.
- **Relay (helper)**: a peer that pings a target on someone else's behalf and
  forwards the reply.
- **k / indirect_probes**: how many helpers you ask.
- **False positive**: wrongly declaring a healthy node failed. Indirect probes
  exist to reduce these.

## Commit and tag

```bash
git add .
git commit -m "feat(ch03): indirect probes (ping-req) to survive a single bad link"
git tag ch03
```

Next up: [Chapter 04 - Suspicion and refutation](../04-suspicion-and-refutation/),
where SUSPECT becomes a timed state on its way to DEAD, and a wrongly accused
node gets to clear its own name by raising its incarnation.
