"""The agent: a node that actually runs the protocol.

Everything so far has been driven by hand, one method call at a time. The agent
is the thin layer that turns those calls into a living process: it binds a UDP
socket, drives the failure detector on a background thread, and feeds it the
messages that arrive.

The agent is deliberately dumb. It owns a thread and a socket and nothing else
of substance; every real decision belongs to the `FailureDetector`. That is why
it holds no interesting logic to unit test, and, like the socket transport, it is
covered by an integration test (``tests/test_agent.py``) rather than the unit
coverage gate.

One design rule keeps it correct without a tangle of locks: **only the loop
thread ever touches the detector or the membership list**. Reads from the outside
(a dashboard asking "who is alive?") are served from a snapshot the loop refreshes
each iteration, guarded by a single lock. `join` runs before the thread starts,
so it is safe too.
"""

import threading

from swimcluster.clock import MonotonicClock
from swimcluster.detector import FailureDetector
from swimcluster.membership import Address, Member, Membership, MemberState
from swimcluster.udp import UdpTransport


class SwimAgent:
    """A running SWIM node bound to a UDP address.

    Parameters mirror the detector's timing knobs, scaled down here to sensible
    real-time defaults. ``poll`` is how often the loop wakes to service the
    socket even when no message arrives.
    """

    def __init__(
        self,
        bind: Address,
        *,
        period: float = 1.0,
        probe_timeout: float = 0.3,
        suspicion_timeout: float = 3.0,
        poll: float = 0.05,
    ) -> None:
        self._transport = UdpTransport(bind)
        self._me = self._transport.address
        self._clock = MonotonicClock()
        self._membership = Membership(self._me)
        self._detector = FailureDetector(
            self._me,
            self._membership,
            self._transport,
            self._clock,
            period=period,
            probe_timeout=probe_timeout,
            suspicion_timeout=suspicion_timeout,
        )
        self._period = period
        self._poll = poll
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._snapshot: list[Member] = self._membership.members()

    @property
    def address(self) -> Address:
        """The address this node advertises as itself."""
        return self._me

    def join(self, seed: Address) -> None:
        """Bootstrap into a cluster through a known peer.

        We record the seed as alive so we start probing it, and queue our own
        alive record for gossip so the seed (and, through it, everyone else)
        learns we have arrived.
        """
        self._membership.apply(Member(address=seed, state=MemberState.ALIVE, incarnation=0))
        self._detector.announce()

    def start(self) -> None:
        """Launch the background loop."""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the loop and close the socket."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self._transport.close()

    def snapshot(self) -> list[Member]:
        """The most recent view of the membership list, safe to read from anywhere."""
        with self._lock:
            return list(self._snapshot)

    def _run(self) -> None:
        next_tick = self._clock.now()
        while not self._stop.is_set():
            # Block briefly for the next message, then drain any others that have
            # queued up so we never fall behind the incoming traffic.
            message = self._transport.receive(timeout=self._poll)
            while message is not None:
                self._detector.receive(message)
                message = self._transport.receive(timeout=0.0)
            now = self._clock.now()
            if now >= next_tick:
                self._detector.tick()
                next_tick = now + self._period
            self._detector.check()
            with self._lock:
                self._snapshot = self._membership.members()
