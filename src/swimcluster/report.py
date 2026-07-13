"""Turning a membership snapshot into plain records for the web view.

The browser dashboard receives the cluster state as JSON. This module is the
pure step that shapes a list of members into simple dictionaries, one per node,
ready to be serialized. Keeping it separate from the HTTP server means the
shaping is testable on its own, while the server (which streams these records
over Server-Sent Events) stays a thin, untested shell.
"""

from collections.abc import Callable

from swimcluster.membership import Address, Member

# One node, as the browser sees it.
Record = dict[str, object]


def to_records(members: list[Member], name_of: Callable[[Address], str]) -> list[Record]:
    """Shape members into JSON-ready records, sorted by friendly name."""
    records: list[Record] = []
    for member in members:
        record: Record = {
            "name": name_of(member.address),
            "address": f"{member.address[0]}:{member.address[1]}",
            "state": member.state.value,
            "incarnation": member.incarnation,
        }
        records.append(record)
    records.sort(key=lambda record: str(record["name"]))
    return records
