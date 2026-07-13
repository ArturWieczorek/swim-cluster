"""Turning snapshots into events: what changed since last time.

The dashboard wants two things: the current state of every member, and a log of
notable moments ("pool2 was suspected", "pool2 recovered"). The membership list
gives us the first directly. The second we derive by comparing two consecutive
snapshots and noticing what moved. That comparison is a small pure function, easy
to test, and it is all this module is.
"""

from dataclasses import dataclass

from swimcluster.membership import Address, Member, MemberState

# A human-readable label for each destination state, plus "joined" for a member
# we are seeing for the first time.
_LABELS: dict[MemberState, str] = {
    MemberState.ALIVE: "recovered",
    MemberState.SUSPECT: "suspected",
    MemberState.DEAD: "died",
    MemberState.LEFT: "left",
}


@dataclass(frozen=True)
class Event:
    """One notable moment: a member arrived, or changed state."""

    address: Address
    state: MemberState
    incarnation: int
    kind: str


def diff(old: list[Member], new: list[Member]) -> list[Event]:
    """The events that turn the ``old`` snapshot into the ``new`` one.

    A member we have not seen before is a ``joined`` event. A member whose state
    changed is an event labelled by where it landed (``suspected``, ``recovered``,
    ``died``, ``left``). Members that did not change produce nothing.
    """
    old_by_address = {member.address: member for member in old}
    events: list[Event] = []
    for member in new:
        previous = old_by_address.get(member.address)
        if previous is None:
            kind = "joined"
        elif previous.state != member.state:
            kind = _LABELS[member.state]
        else:
            continue
        events.append(
            Event(
                address=member.address,
                state=member.state,
                incarnation=member.incarnation,
                kind=kind,
            )
        )
    return events
