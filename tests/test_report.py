"""Tests for shaping snapshots into web records (chapter 10)."""

from swimcluster.health import NodeStats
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


def test_stats_add_metric_fields_when_provided() -> None:
    stats = {A: NodeStats(block_no=42, peers=3, mempool_txs=1, stalled=True, epoch=9)}
    records = to_records([m(A, MemberState.ALIVE)], name_of, lambda addr: stats.get(addr))
    assert records[0]["block_no"] == 42
    assert records[0]["epoch"] == 9
    assert records[0]["peers"] == 3
    assert records[0]["mempool_txs"] == 1
    assert records[0]["stalled"] is True


def test_missing_stats_become_nulls() -> None:
    records = to_records([m(A, MemberState.ALIVE)], name_of, lambda _addr: None)
    assert records[0]["block_no"] is None
    assert records[0]["stalled"] is False


def test_without_a_stats_source_there_are_no_metric_fields() -> None:
    records = to_records([m(A, MemberState.ALIVE)], name_of)
    assert "block_no" not in records[0]
