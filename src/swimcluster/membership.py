"""The membership list: who is in the group, and how we merge two views of it.

This is the heart of SWIM's *weak consistency*. Every node keeps its own copy of
the list. Copies drift apart as news travels, so when two views disagree we need
one clear, deterministic rule for whose version wins. That rule lives here.

Two ideas do all the work:

- Each member is in a **state**: ALIVE, SUSPECT, DEAD, or LEFT.
- Each member carries an **incarnation number**, a version that only the member
  itself is allowed to raise. It is how a node settles arguments about its own
  liveness (see chapter 04): if it hears it is suspected, it re-announces itself
  with a higher incarnation, and the higher number wins everywhere.

The merge rule, applied to an incoming piece of news about some member:

1. A higher incarnation always wins.
2. At the same incarnation, the more serious state wins
   (ALIVE < SUSPECT < DEAD, and LEFT is as final as DEAD).
3. Otherwise the news is stale, and we keep what we have.
"""

import enum
from dataclasses import dataclass

# A member is identified by where it can be reached: a host and a UDP port.
Address = tuple[str, int]


class MemberState(enum.Enum):
    """The four states a member can be in, from healthy to gone."""

    ALIVE = "alive"
    SUSPECT = "suspect"
    DEAD = "dead"
    LEFT = "left"


# How serious each state is. A more serious state wins ties on incarnation.
# ALIVE is the least serious. DEAD (declared failure) and LEFT (a clean exit)
# are both final, so they share the top rank.
_SEVERITY: dict[MemberState, int] = {
    MemberState.ALIVE: 0,
    MemberState.SUSPECT: 1,
    MemberState.DEAD: 2,
    MemberState.LEFT: 2,
}


@dataclass(frozen=True)
class Member:
    """One node as seen from here: where it is, how it is, and which version.

    Frozen (immutable) on purpose. Updating a member means replacing its record,
    never mutating it in place, which keeps the merge logic easy to reason about.
    """

    address: Address
    state: MemberState
    incarnation: int

    def supersedes(self, other: "Member") -> bool:
        """Is this record newer news than ``other`` about the same member?

        Applies the merge rule. Comparing records for two different addresses is
        a programming error, so we guard against it.
        """
        if self.address != other.address:
            msg = (
                "cannot compare members with different addresses: "
                f"{self.address} vs {other.address}"
            )
            raise ValueError(msg)
        if self.incarnation != other.incarnation:
            return self.incarnation > other.incarnation
        return _SEVERITY[self.state] > _SEVERITY[other.state]


class Membership:
    """This node's own view of the whole group, and the merge that maintains it.

    The node's own address is ``me``. It starts ALIVE at incarnation 0 and is
    always present in the list.
    """

    def __init__(self, me: Address, incarnation: int = 0) -> None:
        self._me = me
        self._members: dict[Address, Member] = {
            me: Member(address=me, state=MemberState.ALIVE, incarnation=incarnation)
        }

    @property
    def me(self) -> Address:
        """The address of this node."""
        return self._me

    def get(self, address: Address) -> Member | None:
        """Return the record for ``address``, or ``None`` if we have never heard of it."""
        return self._members.get(address)

    def members(self) -> list[Member]:
        """Every member we know about, in a stable order (sorted by address)."""
        return [self._members[a] for a in sorted(self._members)]

    def alive_others(self) -> list[Member]:
        """Members other than us that are still reachable (ALIVE or SUSPECT).

        These are the peers worth probing: not ourselves, and not the ones we
        have already written off as DEAD or LEFT.
        """
        reachable = {MemberState.ALIVE, MemberState.SUSPECT}
        return [m for m in self.members() if m.address != self._me and m.state in reachable]

    def apply(self, update: Member) -> Member | None:
        """Merge one piece of news into our view.

        Returns the record that is now current **if the update changed anything**
        (that is, if it was genuinely newer news worth passing on), or ``None`` if
        the update was stale and ignored. That "is this news?" answer is exactly
        what drives gossip in chapter 05.
        """
        current = self._members.get(update.address)
        if current is None or update.supersedes(current):
            self._members[update.address] = update
            return update
        return None
