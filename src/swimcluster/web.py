"""A tiny web view: stream the cluster's health to a browser.

This serves one self-contained HTML page and a Server-Sent Events (SSE) stream.
The page opens the stream, and every interval we push the current membership as
JSON; the page redraws itself. SSE is a good fit here: it is one-way (server to
browser), plain HTTP, and built into every browser via `EventSource`, so the page
needs no framework and no dependencies.

Everything here touches the network and runs a server loop, so, like the socket
transport and the terminal loop, this module is excluded from the coverage gate.
The one piece of real logic, shaping a snapshot into records, lives in the pure
`report` module and is tested there.
"""

import json
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from swimcluster.health import NodeStats
from swimcluster.membership import Address, Member
from swimcluster.report import to_records

# The browser page lives at the repo root so it can be opened and read on its
# own. If it is ever missing, we fall back to a minimal inline page.
_PAGE_PATH = Path(__file__).resolve().parents[2] / "web" / "index.html"
_FALLBACK_PAGE = (
    "<!doctype html><meta charset=utf-8><title>swim-cluster</title>"
    "<pre id=o>connecting...</pre><script>"
    "new EventSource('/events').onmessage=e=>"
    "document.getElementById('o').textContent=e.data;</script>"
)

# A "source" is anything with a snapshot() returning the current members, which
# is exactly what CardanoMonitor and SwimAgent both provide.
SnapshotFn = Callable[[], list[Member]]
NameFn = Callable[[Address], str]
StatsFn = Callable[[Address], NodeStats | None]


def _load_page() -> str:
    try:
        return _PAGE_PATH.read_text(encoding="utf-8")
    except OSError:
        return _FALLBACK_PAGE


def run(
    snapshot: SnapshotFn,
    name_of: NameFn,
    *,
    stats_of: StatsFn | None = None,
    host: str = "127.0.0.1",
    port: int = 8099,
    interval: float = 1.0,
) -> None:
    """Serve the dashboard until interrupted."""
    page = _load_page().encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args: object) -> None:
            return  # keep the console clean; the dashboard is the output

        def do_GET(self) -> None:
            if self.path == "/events":
                self._serve_events()
            else:
                self._serve_page()

        def _serve_page(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            self.wfile.write(page)

        def _serve_events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            try:
                while True:
                    records = to_records(snapshot(), name_of, stats_of)
                    frame = f"data: {json.dumps(records)}\n\n"
                    self.wfile.write(frame.encode("utf-8"))
                    self.wfile.flush()
                    time.sleep(interval)
            except (BrokenPipeError, ConnectionResetError):
                return  # the browser tab was closed; end this stream quietly

    server = ThreadingHTTPServer((host, port), Handler)
    print(f"swim-cluster web view on http://{host}:{port}  (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.shutdown()
