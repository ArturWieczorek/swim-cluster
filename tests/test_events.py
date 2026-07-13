"""Tests for deriving events from consecutive snapshots (chapter 08)."""

from swimcluster.events import diff
from swimcluster.membership import Address, Member, MemberState

A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)


def m(addr: Address, state: MemberState, inc: int = 0) -> Member:
    return Member(address=addr, state=state, incarnation=inc)


class TestDiff:
    def test_a_new_member_is_a_join(self) -> None:
        events = diff([], [m(A, MemberState.ALIVE)])
        assert len(events) == 1
        assert events[0].address == A
        assert events[0].kind == "joined"

    def test_no_change_produces_no_events(self) -> None:
        before = [m(A, MemberState.ALIVE)]
        assert diff(before, before) == []

    def test_a_transition_is_labelled_by_where_it_lands(self) -> None:
        before = [m(A, MemberState.ALIVE)]
        after = [m(A, MemberState.SUSPECT, inc=0)]
        (event,) = diff(before, after)
        assert event.kind == "suspected"

    def test_recovery_and_death_and_leaving_are_labelled(self) -> None:
        before = [m(A, MemberState.SUSPECT), m(B, MemberState.SUSPECT)]
        after = [m(A, MemberState.ALIVE, inc=1), m(B, MemberState.DEAD)]
        kinds = {e.address: e.kind for e in diff(before, after)}
        assert kinds == {A: "recovered", B: "died"}

        left = diff([m(A, MemberState.ALIVE)], [m(A, MemberState.LEFT)])
        assert left[0].kind == "left"

    def test_several_changes_are_all_reported(self) -> None:
        before = [m(A, MemberState.ALIVE)]
        after = [m(A, MemberState.SUSPECT), m(B, MemberState.ALIVE)]
        assert len(diff(before, after)) == 2
