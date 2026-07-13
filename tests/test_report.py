"""Tests for shaping snapshots into web records (chapter 10)."""

from swimcluster.membership import Address, Member, MemberState
from swimcluster.report import to_records

A: Address = ("127.0.0.1", 23000)
B: Address = ("127.0.0.1", 23005)

NAMES = {A: "bft1", B: "pool1"}


def name_of(address: Address) -> str:
    return NAMES[address]


def m(addr: Address, state: MemberState, inc: int = 0) -> Member:
    return Member(address=addr, state=state, incarnation=inc)


def test_records_carry_name_address_state_and_incarnation() -> None:
    records = to_records([m(A, MemberState.ALIVE, 2)], name_of)
    assert records == [
        {"name": "bft1", "address": "127.0.0.1:23000", "state": "alive", "incarnation": 2}
    ]


def test_records_are_sorted_by_friendly_name() -> None:
    records = to_records([m(B, MemberState.DEAD), m(A, MemberState.ALIVE)], name_of)
    assert [r["name"] for r in records] == ["bft1", "pool1"]


def test_states_are_rendered_as_their_lowercase_names() -> None:
    records = to_records([m(A, MemberState.SUSPECT)], name_of)
    assert records[0]["state"] == "suspect"
