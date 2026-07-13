"""Turning a membership snapshot into plain records for the web view.

The browser dashboard receives the cluster state as JSON. This module is the
pure step that shapes a list of members into simple dictionaries, one per node,
ready to be serialized. Keeping it separate from the HTTP server means the
shaping is testable on its own, while the server (which streams these records
over Server-Sent Events) stays a thin, untested shell.
"""

from collections.abc import Callable

from swimcluster.health import NodeStats
from swimcluster.membership import Address, Member

# One node, as the browser sees it.
Record = dict[str, object]

StatsFn = Callable[[Address], NodeStats | None]


def to_records(
    members: list[Member],
    name_of: Callable[[Address], str],
    stats_of: StatsFn | None = None,
) -> list[Record]:
    """Shape members into JSON-ready records, sorted by friendly name.

    When ``stats_of`` is given, each record also carries the node's block height,
    peer count, mempool size, and stalled flag (as ``null`` when unknown).
    """
    records: list[Record] = []
    for member in members:
        record: Record = {
            "name": name_of(member.address),
            "address": f"{member.address[0]}:{member.address[1]}",
            "state": member.state.value,
            "incarnation": member.incarnation,
        }
        if stats_of is not None:
            stats = stats_of(member.address)
            record["block_no"] = stats.block_no if stats else None
            record["epoch"] = stats.epoch if stats else None
            record["peers"] = stats.peers if stats else None
            record["mempool_txs"] = stats.mempool_txs if stats else None
            record["stalled"] = stats.stalled if stats else False
        records.append(record)
    records.sort(key=lambda record: str(record["name"]))
    return records
