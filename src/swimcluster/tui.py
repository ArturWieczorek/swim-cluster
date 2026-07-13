"""The live terminal loop: redraw the dashboard on a timer.

This is the untestable shell around the pure `Dashboard`. It reads a snapshot
from a source, feeds it to the dashboard, clears the screen, and prints the new
frame, over and over until interrupted. All the interesting logic is in
``dashboard.py``; this file only handles the clock, the screen, and Ctrl-C, so it
is excluded from the coverage gate.

A "source" is anything with a ``snapshot()`` returning the current members, which
is exactly what `SwimAgent` (chapter 07) and the Cardano monitor (chapter 09)
both provide.
"""

import sys
import time
from collections.abc import Callable
from typing import Protocol, TextIO

from swimcluster.dashboard import Dashboard
from swimcluster.health import NodeStats
from swimcluster.membership import Address, Member

# ANSI: clear the whole screen and move the cursor to the top-left.
_CLEAR = "\x1b[2J\x1b[H"


class SnapshotSource(Protocol):
    """Anything that can report the current membership."""

    def snapshot(self) -> list[Member]: ...


def run(
    source: SnapshotSource,
    *,
    title: str = "SWIM cluster",
    interval: float = 1.0,
    name_of: Callable[[Address], str] | None = None,
    stats_of: Callable[[Address], NodeStats | None] | None = None,
    stream: TextIO = sys.stdout,
) -> None:
    """Draw the cluster live until the user presses Ctrl-C."""
    dashboard = Dashboard(title, name_of=name_of, stats_of=stats_of)
    try:
        while True:
            dashboard.update(source.snapshot())
            stream.write(_CLEAR)
            stream.write(dashboard.render())
            stream.write("\n")
            stream.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        stream.write("\n")
        stream.flush()
