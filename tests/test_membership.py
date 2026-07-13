"""Tests for the membership list and its merge rule.

These pin down the single most important piece of SWIM: given two versions of
the truth about a member, which one wins. Everything later depends on this being
exactly right, so we are thorough here.
"""

import pytest

from swimcluster.membership import Address, Member, Membership, MemberState

ME: Address = ("10.0.0.1", 7946)
A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)


def alive(addr: Address, inc: int = 0) -> Member:
    return Member(address=addr, state=MemberState.ALIVE, incarnation=inc)


def suspect(addr: Address, inc: int = 0) -> Member:
    return Member(address=addr, state=MemberState.SUSPECT, incarnation=inc)


def dead(addr: Address, inc: int = 0) -> Member:
    return Member(address=addr, state=MemberState.DEAD, incarnation=inc)


def left(addr: Address, inc: int = 0) -> Member:
    return Member(address=addr, state=MemberState.LEFT, incarnation=inc)


class TestNewMembership:
    def test_starts_with_only_me_alive(self) -> None:
        m = Membership(ME)
        assert m.me == ME
        assert m.members() == [alive(ME, 0)]

    def test_me_can_start_at_a_given_incarnation(self) -> None:
        m = Membership(ME, incarnation=5)
        assert m.get(ME) == alive(ME, 5)

    def test_unknown_member_is_none(self) -> None:
        assert Membership(ME).get(A) is None


class TestApplyAddsAndUpdates:
    def test_a_brand_new_member_is_added_and_returned(self) -> None:
        m = Membership(ME)
        applied = m.apply(alive(A, 0))
        assert applied == alive(A, 0)
        assert m.get(A) == alive(A, 0)

    def test_higher_incarnation_wins(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 0))
        assert m.apply(alive(A, 3)) == alive(A, 3)
        assert m.get(A) == alive(A, 3)

    def test_lower_incarnation_is_ignored(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 5))
        assert m.apply(alive(A, 2)) is None
        assert m.get(A) == alive(A, 5)


class TestMergeRuleAtEqualIncarnation:
    def test_suspect_beats_alive(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 4))
        assert m.apply(suspect(A, 4)) == suspect(A, 4)

    def test_alive_does_not_beat_suspect_at_same_incarnation(self) -> None:
        m = Membership(ME)
        m.apply(suspect(A, 4))
        assert m.apply(alive(A, 4)) is None
        assert m.get(A) == suspect(A, 4)

    def test_dead_beats_suspect_and_alive(self) -> None:
        m = Membership(ME)
        m.apply(suspect(A, 4))
        assert m.apply(dead(A, 4)) == dead(A, 4)

    def test_same_state_same_incarnation_is_not_news(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 4))
        assert m.apply(alive(A, 4)) is None


class TestTerminalStates:
    def test_dead_is_only_undone_by_a_higher_incarnation(self) -> None:
        m = Membership(ME)
        m.apply(dead(A, 4))
        assert m.apply(alive(A, 4)) is None
        assert m.apply(alive(A, 5)) == alive(A, 5)

    def test_left_is_as_final_as_dead(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 2))
        assert m.apply(left(A, 2)) == left(A, 2)
        assert m.apply(alive(A, 2)) is None


class TestSupersedesGuards:
    def test_comparing_different_addresses_is_an_error(self) -> None:
        with pytest.raises(ValueError, match="different addresses"):
            alive(A, 0).supersedes(alive(B, 0))


class TestViews:
    def test_members_are_sorted_by_address(self) -> None:
        m = Membership(B)
        m.apply(alive(A, 0))
        m.apply(alive(ME, 0))
        assert [x.address for x in m.members()] == sorted([ME, A, B])

    def test_alive_others_excludes_me_and_the_gone(self) -> None:
        m = Membership(ME)
        m.apply(alive(A, 0))
        m.apply(suspect(B, 0))
        assert {x.address for x in m.alive_others()} == {A, B}

        m.apply(dead(A, 1))
        m.apply(left(B, 1))
        assert m.alive_others() == []
