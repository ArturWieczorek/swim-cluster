"""Time, made injectable so tests never have to wait.

A failure detector is all about time: wait this long for a reply, then act. If
our tests used the real wall clock they would be slow and flaky. So the detector
never calls ``time`` directly. It asks a `Clock` for the current moment, and in
tests we hand it a `FakeClock` we can move forward by hand.

This is the single most useful trick for testing time-based code: make time a
dependency you pass in, not a global you reach for.
"""

import time
from typing import Protocol


class Clock(Protocol):
    """Anything that can tell the time in seconds.

    ``now()`` returns a monotonically non-decreasing number of seconds. Only
    differences between two readings are meaningful, never the absolute value.
    """

    def now(self) -> float: ...


class MonotonicClock:
    """The real clock, backed by ``time.monotonic()``.

    Monotonic means it never jumps backwards, even if the system clock is
    adjusted, which is exactly what a timer needs.
    """

    def now(self) -> float:
        return time.monotonic()


class FakeClock:
    """A clock that only moves when a test tells it to.

    Start it at any value, read it with ``now()``, and push it forward with
    ``advance(seconds)``. Nothing happens on its own, which makes every timeout
    in the detector completely deterministic.
    """

    def __init__(self, start: float = 0.0) -> None:
        self._t = start

    def now(self) -> float:
        return self._t

    def advance(self, seconds: float) -> None:
        if seconds < 0:
            msg = "time only moves forward; cannot advance by a negative amount"
            raise ValueError(msg)
        self._t += seconds
