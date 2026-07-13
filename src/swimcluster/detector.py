"""The failure detector: the loop that decides who is still alive.

This is the engine of SWIM. Chapter 02 built the **direct probe**: ping one peer
per period, and if it does not answer, mark it SUSPECT. This chapter adds the
step that makes SWIM robust to a single unreliable link, the **indirect probe**,
also called ``ping-req``.

The failure of a single direct ping is weak evidence. Maybe the target is down;
but maybe the one network path between us and it just dropped a packet. Before we
condemn it, we ask a few other peers to try reaching it for us:

```
   period starts
     |
     |  send Ping to target
     v
   wait probe_timeout
     |
     +-- got Ack?  -> alive, done
     |
     |  no Ack:  pick k other peers, send each a PingReq("ping target for me")
     v
   wait for the rest of the period
     |
     +-- any relay reports an Ack?  -> alive, done
     |
     |  still nothing from anyone
     v
   mark target SUSPECT
```

If the target is reachable from *any* of us, it survives. Only when it is
unreachable from the prober and from k independent helpers do we suspect it. That
is a much stronger signal than one lost packet.

Two design choices, as before, keep this testable and forward-compatible: time
is injected (the detector never sleeps), and the work is split into `tick`,
`check`, and `receive` so tests and the running agent can drive it step by step.
"""

import random
from dataclasses import dataclass

from swimcluster.clock import Clock
from swimcluster.membership import Address, Member, Membership, MemberState
from swimcluster.messages import Ack, Message, Ping, PingReq
from swimcluster.transport import Transport


@dataclass
class _Probe:
    """Bookkeeping for the one probe in flight during a period.

    A probe has two deadlines: ``direct_deadline`` is when we give up on the
    direct ping and fan out indirect ones; ``expire`` is the end of the period,
    when, if still unanswered, the target is suspected.
    """

    seq: int
    target: Address
    direct_deadline: float
    expire: float
    acked: bool = False
    indirect_sent: bool = False


class FailureDetector:
    """One node's failure detector.

    Parameters:
        me: this node's address.
        membership: this node's view of the group (see chapter 01).
        transport: how to send messages out.
        clock: the source of time.
        period: seconds between the start of one probe and the next.
        probe_timeout: how long to wait for a direct ack before falling back to
            indirect probes. Must be no longer than the period.
        indirect_probes: how many peers to ask for help (the ``k`` in ping-req).
        rng: the randomness used to shuffle probe order and pick relays. Pass a
            seeded ``random.Random`` in tests for reproducibility.
    """

    def __init__(
        self,
        me: Address,
        membership: Membership,
        transport: Transport,
        clock: Clock,
        *,
        period: float = 1.0,
        probe_timeout: float = 0.3,
        indirect_probes: int = 3,
        rng: random.Random | None = None,
    ) -> None:
        if probe_timeout > period:
            msg = "probe_timeout must not be longer than the protocol period"
            raise ValueError(msg)
        self._me = me
        self._membership = membership
        self._transport = transport
        self._clock = clock
        self._period = period
        self._probe_timeout = probe_timeout
        self._indirect_probes = indirect_probes
        self._rng = rng if rng is not None else random.Random()
        self._seq = 0
        self._probe: _Probe | None = None
        self._order: list[Address] = []
        # Relays we are running on behalf of others: the ping seq we sent to a
        # target maps to (origin, origin_seq, target) so we can forward the ack.
        self._relays: dict[int, tuple[Address, int, Address]] = {}

    def tick(self) -> None:
        """Begin a new protocol period: resolve the last probe, start a new one."""
        self.check()
        target = self._next_target()
        if target is None:
            self._probe = None
            return
        self._seq += 1
        now = self._clock.now()
        self._probe = _Probe(
            seq=self._seq,
            target=target,
            direct_deadline=now + self._probe_timeout,
            expire=now + self._period,
        )
        self._transport.send(target, Ping(seq=self._seq, source=self._me))

    def check(self) -> None:
        """Advance the in-flight probe: fan out indirect probes, or suspect."""
        probe = self._probe
        if probe is None or probe.acked:
            return
        now = self._clock.now()
        if not probe.indirect_sent and now >= probe.direct_deadline:
            self._begin_indirect(probe)
        elif now >= probe.expire:
            self._suspect(probe.target)
            self._probe = None

    def receive(self, message: Message) -> None:
        """Handle one incoming message: answer probes, relay, resolve our own."""
        if isinstance(message, Ping):
            self._transport.send(message.source, Ack(seq=message.seq, source=self._me))
        elif isinstance(message, PingReq):
            self._relay(message)
        elif isinstance(message, Ack):
            self._handle_ack(message)

    def _begin_indirect(self, probe: _Probe) -> None:
        """The direct ping timed out. Ask k peers to probe the target for us."""
        relays = self._pick_relays(probe.target)
        if not relays:
            # Nobody can help. There is nothing to wait for, so suspect now.
            self._suspect(probe.target)
            self._probe = None
            return
        probe.indirect_sent = True
        for relay in relays:
            self._transport.send(
                relay, PingReq(seq=probe.seq, source=self._me, target=probe.target)
            )

    def _relay(self, request: PingReq) -> None:
        """Act as a helper: ping the request's target on the origin's behalf."""
        self._seq += 1
        relay_seq = self._seq
        self._relays[relay_seq] = (request.source, request.seq, request.target)
        self._transport.send(request.target, Ping(seq=relay_seq, source=self._me))

    def _handle_ack(self, ack: Ack) -> None:
        """An ack landed: it answers our probe, or a probe we relayed for someone."""
        probe = self._probe
        if probe is not None and ack.seq == probe.seq:
            probe.acked = True
            self._probe = None
            return
        origin = self._relays.pop(ack.seq, None)
        if origin is not None:
            source, origin_seq, target = origin
            self._transport.send(source, Ack(seq=origin_seq, source=target))

    def _next_target(self) -> Address | None:
        """Pick the next peer to probe, round-robin over a randomized order."""
        others = {m.address for m in self._membership.alive_others()}
        if not others:
            self._order = []
            return None
        # Drop any queued targets that have since left the reachable set.
        self._order = [a for a in self._order if a in others]
        if not self._order:
            self._order = list(others)
            self._rng.shuffle(self._order)
        return self._order.pop(0)

    def _pick_relays(self, target: Address) -> list[Address]:
        """Choose up to k reachable peers, other than the target, to help probe."""
        candidates = [m.address for m in self._membership.alive_others() if m.address != target]
        if not candidates:
            return []
        k = min(self._indirect_probes, len(candidates))
        return self._rng.sample(candidates, k)

    def _suspect(self, target: Address) -> None:
        """Mark a peer SUSPECT if we currently believe it is alive."""
        current = self._membership.get(target)
        if current is not None and current.state == MemberState.ALIVE:
            self._membership.apply(
                Member(
                    address=target,
                    state=MemberState.SUSPECT,
                    incarnation=current.incarnation,
                )
            )
