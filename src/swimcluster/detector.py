"""The failure detector: the loop that decides who is still alive.

This is the engine of SWIM. In this chapter it does the simplest useful thing,
called a **direct probe**:

- Once per **protocol period** (a fixed interval, say one second), pick one peer
  and send it a `Ping`.
- If that peer sends back an `Ack` in time, it is alive. Good.
- If no `Ack` arrives before the probe times out, we treat the peer as failed
  and mark it `SUSPECT`.

Two design choices make this testable and forward-compatible:

- **Time is injected.** The detector reads the clock we give it and never sleeps.
  A test advances a `FakeClock` to make a probe time out on demand.
- **The work is split into three small methods**: `tick` starts a period,
  `check` resolves any timed-out probe, and `receive` handles an incoming
  message. The running agent in chapter 07 will call these; the tests call them
  directly.

Peers are probed **round-robin over a randomized order**: we shuffle the list of
peers once, probe each in turn, and reshuffle when the list is exhausted. This
spreads probes evenly while staying unpredictable, which matters once faults are
adversarial.
"""

import random
from dataclasses import dataclass

from swimcluster.clock import Clock
from swimcluster.membership import Address, Member, Membership, MemberState
from swimcluster.messages import Ack, Message, Ping
from swimcluster.transport import Transport


@dataclass
class _Probe:
    """Bookkeeping for the one probe in flight during a period."""

    seq: int
    target: Address
    deadline: float
    acked: bool = False


class FailureDetector:
    """One node's failure detector.

    Parameters:
        me: this node's address.
        membership: this node's view of the group (see chapter 01).
        transport: how to send messages out.
        clock: the source of time.
        period: seconds between the start of one probe and the next.
        probe_timeout: how long to wait for a direct ack before giving up. Must
            be no longer than the period.
        rng: the randomness used to shuffle probe order. Pass a seeded
            ``random.Random`` in tests for reproducibility.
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
        self._rng = rng if rng is not None else random.Random()
        self._seq = 0
        self._probe: _Probe | None = None
        self._order: list[Address] = []

    def tick(self) -> None:
        """Begin a new protocol period: resolve the last probe, start a new one."""
        self.check()
        target = self._next_target()
        if target is None:
            self._probe = None
            return
        self._seq += 1
        now = self._clock.now()
        self._probe = _Probe(seq=self._seq, target=target, deadline=now + self._probe_timeout)
        self._transport.send(target, Ping(seq=self._seq, source=self._me))

    def check(self) -> None:
        """Resolve the in-flight probe if its deadline has passed with no ack."""
        probe = self._probe
        if probe is None or probe.acked:
            return
        if self._clock.now() >= probe.deadline:
            self._suspect(probe.target)
            self._probe = None

    def receive(self, message: Message) -> None:
        """Handle one incoming message: answer pings, resolve our own probe."""
        if isinstance(message, Ping):
            self._transport.send(message.source, Ack(seq=message.seq, source=self._me))
        elif isinstance(message, Ack):
            probe = self._probe
            if probe is not None and message.seq == probe.seq:
                probe.acked = True
                self._probe = None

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
