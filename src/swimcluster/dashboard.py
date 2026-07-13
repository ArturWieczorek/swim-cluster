"""Drawing the cluster: turning membership into a readable frame of text.

This module is pure. Give a `Dashboard` a fresh membership snapshot and it
returns a string: a titled table of members coloured by state, and a short log
of recent events. It holds no sockets and no threads, so it is fully unit tested.
The live loop that clears the screen and prints these frames on a timer lives in
``tui.py``, which is where the untestable terminal handling is kept.

Keeping the drawing separate from the looping is the same split we used for the
transport: the interesting logic is testable, and the part that touches the
outside world is a thin shell around it.
"""

from collections import deque
from collections.abc import Callable

from swimcluster.events import Event, diff
from swimcluster.health import NodeStats
from swimcluster.membership import Address, Member, MemberState

# ANSI colour codes, one per state. Used only when colour is enabled.
_RESET = "\x1b[0m"
_COLORS: dict[MemberState, str] = {
    MemberState.ALIVE: "\x1b[32m",  # green
    MemberState.SUSPECT: "\x1b[33m",  # yellow
    MemberState.DEAD: "\x1b[31m",  # red
    MemberState.LEFT: "\x1b[90m",  # grey
}


def _default_name(address: Address) -> str:
    return f"{address[0]}:{address[1]}"


def colorize(text: str, state: MemberState, *, enabled: bool) -> str:
    """Wrap ``text`` in the colour for ``state``, or return it plain."""
    if not enabled:
        return text
    return f"{_COLORS[state]}{text}{_RESET}"


class Dashboard:
    """Builds text frames from a stream of membership snapshots.

    Parameters:
        title: heading shown at the top of the frame.
        use_color: whether to wrap states in ANSI colour codes.
        log_size: how many recent events to keep in the log.
        name_of: optional function mapping an address to a friendly name. The
            Cardano monitor (chapter 09) uses this to show ``pool2`` instead of
            ``127.0.0.1:23010``.
        stats_of: optional function returning per-node health metrics (block
            height, peers, stalled), shown after each member's state. The Cardano
            monitor (chapter 13) provides this.
    """

    def __init__(
        self,
        title: str = "SWIM cluster",
        *,
        use_color: bool = True,
        log_size: int = 10,
        name_of: Callable[[Address], str] | None = None,
        stats_of: Callable[[Address], NodeStats | None] | None = None,
    ) -> None:
        self._title = title
        self._use_color = use_color
        self._name_of = name_of if name_of is not None else _default_name
        self._stats_of = stats_of
        self._members: list[Member] = []
        self._log: deque[Event] = deque(maxlen=log_size)

    def update(self, members: list[Member]) -> list[Event]:
        """Take in a new snapshot, record any events, and return them."""
        events = diff(self._members, members)
        self._log.extend(events)
        self._members = sorted(members, key=lambda m: m.address)
        return events

    def counts(self) -> dict[MemberState, int]:
        """How many members are in each state, for a summary line."""
        tally: dict[MemberState, int] = dict.fromkeys(MemberState, 0)
        for member in self._members:
            tally[member.state] += 1
        return tally

    def render(self) -> str:
        """Build the current frame as one string."""
        lines = [self._title, "=" * len(self._title), ""]
        lines.extend(self._member_lines())
        lines.append("")
        lines.append(self._summary_line())
        lines.append("")
        lines.extend(self._log_lines())
        return "\n".join(lines)

    def _member_lines(self) -> list[str]:
        if not self._members:
            return ["  (no members yet)"]
        width = max(len(self._name_of(m.address)) for m in self._members)
        lines = []
        for member in self._members:
            name = self._name_of(member.address).ljust(width)
            state = colorize(
                member.state.value.upper().ljust(7), member.state, enabled=self._use_color
            )
            line = f"  {name}  {state}  inc {member.incarnation}"
            lines.append(line + self._stats_suffix(member.address))
        return lines

    def _stats_suffix(self, address: Address) -> str:
        """The metrics tail for a member line, or empty if no metrics are tracked."""
        if self._stats_of is None:
            return ""
        stats = self._stats_of(address)
        if stats is None:
            return ""
        parts = []
        if stats.epoch is not None:
            parts.append(f"epoch {stats.epoch}")
        if stats.block_no is not None:
            parts.append(f"block {stats.block_no}")
        if stats.peers is not None:
            parts.append(f"peers {stats.peers}")
        if stats.mempool_txs is not None:
            parts.append(f"mempool {stats.mempool_txs}")
        suffix = "  " + "  ".join(parts) if parts else ""
        if stats.stalled:
            # STALLED is a warning, so it borrows the SUSPECT colour.
            suffix += "  " + colorize("STALLED", MemberState.SUSPECT, enabled=self._use_color)
        return suffix

    def _summary_line(self) -> str:
        tally = self.counts()
        parts = [f"{tally[state]} {state.value}" for state in MemberState]
        return "  " + ", ".join(parts)

    def _log_lines(self) -> list[str]:
        if not self._log:
            return ["recent: (nothing yet)"]
        lines = ["recent:"]
        for event in self._log:
            name = self._name_of(event.address)
            lines.append(f"  {name} {event.kind} (inc {event.incarnation})")
        return lines
