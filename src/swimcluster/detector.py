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
from swimcluster.gossip import Gossip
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
        suspicion_timeout: float = 3.0,
        gossip_multiplier: int = 3,
        max_piggyback: int = 6,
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
        self._suspicion_timeout = suspicion_timeout
        self._gossip = Gossip(multiplier=gossip_multiplier)
        self._max_piggyback = max_piggyback
        # Non-crypto randomness is correct here: it only picks which peer to
        # probe, so a fast, non-secure PRNG is exactly right.
        self._rng = rng if rng is not None else random.Random()  # noqa: S311
        self._seq = 0
        self._probe: _Probe | None = None
        self._order: list[Address] = []
        # Relays we are running on behalf of others: the ping seq we sent to a
        # target maps to (origin, origin_seq, target) so we can forward the ack.
        self._relays: dict[int, tuple[Address, int, Address]] = {}
        # Members we currently suspect: address -> the moment we give up and
        # declare them DEAD unless the suspicion is refuted first.
        self._suspects: dict[Address, float] = {}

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
        self._transport.send(
            target, Ping(seq=self._seq, source=self._me, gossip=self._gossip_payload())
        )

    def check(self) -> None:
        """Move time forward: promote expired suspicions, advance the probe."""
        self._promote_expired_suspects()
        self._advance_probe()

    def _advance_probe(self) -> None:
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

    def _promote_expired_suspects(self) -> None:
        """Any suspect still unrefuted past its deadline is declared DEAD."""
        now = self._clock.now()
        for address, deadline in list(self._suspects.items()):
            if now < deadline:
                continue
            current = self._membership.get(address)
            if current is not None and current.state == MemberState.SUSPECT:
                dead = Member(
                    address=address,
                    state=MemberState.DEAD,
                    incarnation=current.incarnation,
                )
                self._disseminate(self._membership.apply(dead))
            del self._suspects[address]

    def report_reachable(self, address: Address) -> Member | None:
        """Record that a directly observed member is responding.

        This is the external-observation counterpart to a successful probe. It is
        used by the Cardano monitor (chapter 09), where liveness comes from a TCP
        check rather than a SWIM ack. A member already ALIVE needs nothing; one
        that was SUSPECT or DEAD is revived at a higher incarnation so the
        recovery wins the merge and clears any suspicion timer.
        """
        current = self._membership.get(address)
        if current is not None and current.state == MemberState.ALIVE:
            return None
        incarnation = 0 if current is None else current.incarnation + 1
        return self.handle_update(
            Member(address=address, state=MemberState.ALIVE, incarnation=incarnation)
        )

    def report_unreachable(self, address: Address) -> Member | None:
        """Record that a directly observed member did not respond (a failed probe).

        The counterpart to `report_reachable`: it starts the same suspicion timer
        a failed SWIM probe would, so ``check`` will promote the member to DEAD if
        it stays unreachable.
        """
        return self._suspect(address)

    def announce(self) -> None:
        """Queue our own current record for gossip, so peers learn we exist.

        A node calls this when it joins, so its first outgoing messages carry an
        "I am here, alive" update that spreads to the rest of the cluster.
        """
        me_member = self._membership.get(self._me)
        assert me_member is not None  # noqa: S101  (invariant: we are always in our own list)
        self._disseminate(me_member)

    def receive(self, message: Message) -> None:
        """Handle one incoming message: learn its gossip, then act on the message."""
        for update in message.gossip:
            self.handle_update(update)
        if isinstance(message, Ping):
            self._transport.send(
                message.source,
                Ack(seq=message.seq, source=self._me, gossip=self._gossip_payload()),
            )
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
                relay,
                PingReq(
                    seq=probe.seq,
                    source=self._me,
                    target=probe.target,
                    gossip=self._gossip_payload(),
                ),
            )

    def _relay(self, request: PingReq) -> None:
        """Act as a helper: ping the request's target on the origin's behalf."""
        self._seq += 1
        relay_seq = self._seq
        self._relays[relay_seq] = (request.source, request.seq, request.target)
        self._transport.send(
            request.target,
            Ping(seq=relay_seq, source=self._me, gossip=self._gossip_payload()),
        )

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
            self._transport.send(
                source,
                Ack(seq=origin_seq, source=target, gossip=self._gossip_payload()),
            )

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

    def handle_update(self, update: Member) -> Member | None:
        """Take in a piece of membership news, from a peer or from gossip.

        If the news is about *us* and it is bad (SUSPECT or DEAD), we refute it by
        raising our own incarnation and re-declaring ourselves ALIVE. Otherwise we
        merge it in, and start or clear a suspicion timer as the new state
        requires. Returns whatever we now consider current (worth gossiping in
        chapter 05), or ``None`` if the news was stale.
        """
        if update.address == self._me:
            return self._maybe_refute(update)
        applied = self._membership.apply(update)
        if applied is not None:
            if applied.state == MemberState.SUSPECT:
                self._suspects[update.address] = self._clock.now() + self._suspicion_timeout
            else:
                # ALIVE again (recovered) or already gone: no timer needed.
                self._suspects.pop(update.address, None)
            self._disseminate(applied)
        return applied

    def _maybe_refute(self, update: Member) -> Member | None:
        """React to news about ourselves. Bad news gets refuted, not applied."""
        me_member = self._membership.get(self._me)
        assert me_member is not None  # noqa: S101  (invariant: we are always in our own list)
        if update.state != MemberState.ALIVE and update.incarnation >= me_member.incarnation:
            refutation = Member(
                address=self._me,
                state=MemberState.ALIVE,
                incarnation=update.incarnation + 1,
            )
            self._membership.apply(refutation)
            self._disseminate(refutation)
            return refutation
        return None

    def _suspect(self, target: Address) -> Member | None:
        """Mark a peer SUSPECT if we currently believe it is alive, and time it."""
        current = self._membership.get(target)
        if current is None or current.state != MemberState.ALIVE:
            return None
        applied = self._membership.apply(
            Member(
                address=target,
                state=MemberState.SUSPECT,
                incarnation=current.incarnation,
            )
        )
        if applied is not None:
            self._suspects[target] = self._clock.now() + self._suspicion_timeout
            self._disseminate(applied)
        return applied

    def _gossip_payload(self) -> tuple[Member, ...]:
        """The recent updates to attach to the next outgoing message."""
        cluster_size = len(self._membership.members())
        return tuple(self._gossip.take(cluster_size, self._max_piggyback))

    def _disseminate(self, member: Member | None) -> None:
        """Queue a change for gossip, if it was in fact a change."""
        if member is not None:
            self._gossip.add(member)
