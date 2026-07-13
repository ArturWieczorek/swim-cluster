"""Tests for the pure dashboard renderer (chapter 08).

Colour is turned off so we can assert on plain text. We check the frame contents,
the running event log, the summary counts, and the friendly-name hook.
"""

from swimcluster.dashboard import Dashboard, colorize
from swimcluster.health import NodeStats
from swimcluster.membership import Address, Member, MemberState

A: Address = ("10.0.0.2", 7946)
B: Address = ("10.0.0.3", 7946)


def m(addr: Address, state: MemberState, inc: int = 0) -> Member:
    return Member(address=addr, state=state, incarnation=inc)


class TestColorize:
    def test_disabled_returns_plain_text(self) -> None:
        assert colorize("hi", MemberState.ALIVE, enabled=False) == "hi"

    def test_enabled_wraps_in_codes(self) -> None:
        out = colorize("hi", MemberState.DEAD, enabled=True)
        assert out.startswith("\x1b[")
        assert out.endswith("\x1b[0m")
        assert "hi" in out


class TestRendering:
    def test_empty_cluster_says_so(self) -> None:
        d = Dashboard("Cluster", use_color=False)
        d.update([])
        frame = d.render()
        assert "Cluster" in frame
        assert "no members yet" in frame

    def test_members_appear_with_state_and_incarnation(self) -> None:
        d = Dashboard(use_color=False)
        d.update([m(A, MemberState.ALIVE, 0), m(B, MemberState.SUSPECT, 2)])
        frame = d.render()
        assert "10.0.0.2:7946" in frame
        assert "ALIVE" in frame
        assert "SUSPECT" in frame
        assert "inc 2" in frame

    def test_summary_counts_every_state(self) -> None:
        d = Dashboard(use_color=False)
        d.update([m(A, MemberState.ALIVE), m(B, MemberState.DEAD)])
        counts = d.counts()
        assert counts[MemberState.ALIVE] == 1
        assert counts[MemberState.DEAD] == 1
        assert "1 alive" in d.render()

    def test_the_log_records_transitions_across_updates(self) -> None:
        d = Dashboard(use_color=False)
        d.update([m(A, MemberState.ALIVE)])  # joined
        d.update([m(A, MemberState.SUSPECT)])  # suspected
        frame = d.render()
        assert "joined" in frame
        assert "suspected" in frame

    def test_the_log_is_bounded(self) -> None:
        d = Dashboard(use_color=False, log_size=2)
        d.update([m(A, MemberState.ALIVE)])
        d.update([m(A, MemberState.SUSPECT)])
        d.update([m(A, MemberState.DEAD)])
        frame = d.render()
        # Oldest event ("joined") should have been dropped.
        assert "joined" not in frame
        assert "suspected" in frame
        assert "died" in frame

    def test_friendly_names_are_used_when_provided(self) -> None:
        names = {A: "bft1", B: "pool1"}
        d = Dashboard(use_color=False, name_of=lambda addr: names[addr])
        d.update([m(A, MemberState.ALIVE), m(B, MemberState.ALIVE)])
        frame = d.render()
        assert "bft1" in frame
        assert "pool1" in frame
        assert "10.0.0.2" not in frame


class TestMetricsSuffix:
    def test_metrics_and_the_stalled_tag_are_shown(self) -> None:
        stats = {A: NodeStats(block_no=5, peers=3, mempool_txs=2, stalled=True, epoch=9)}
        d = Dashboard(use_color=False, stats_of=lambda addr: stats.get(addr))
        d.update([m(A, MemberState.ALIVE)])
        frame = d.render()
        assert "epoch 9" in frame
        assert "block 5" in frame
        assert "peers 3" in frame
        assert "mempool 2" in frame
        assert "STALLED" in frame

    def test_no_metrics_are_shown_without_a_stats_source(self) -> None:
        d = Dashboard(use_color=False)
        d.update([m(A, MemberState.ALIVE)])
        assert "block" not in d.render()

    def test_a_node_with_no_stats_entry_shows_no_suffix(self) -> None:
        d = Dashboard(use_color=False, stats_of=lambda _addr: None)
        d.update([m(A, MemberState.ALIVE)])
        assert "block" not in d.render()
