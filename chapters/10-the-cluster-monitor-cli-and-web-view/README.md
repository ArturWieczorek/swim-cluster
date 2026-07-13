# Chapter 10 - The cluster monitor CLI and web view

> Goal: ship the thing. A `swim-cluster monitor` command that discovers a running
> local Cardano testnet and shows its health live, in your terminal or in a
> browser. Then the payoff: kill a node and watch it go SUSPECT, then DEAD; restart
> it and watch it rejoin.

## Tying it together

Every piece exists now. This chapter is the wiring that turns them into a tool a
person can run:

```
   cardonnay local_fast testnet   (four real cardano-node processes)
              |
     discover(state_dir)          -> [bft1, pool1, pool2, pool3]
              |
     CardanoMonitor(nodes, tcp_probe, MonotonicClock)
              |
       +------+---------------------------+
       |                                  |
   tui.run (terminal)              web.run (browser, SSE)
```

`cli.py` parses the arguments, discovers the nodes, builds the monitor with the
real TCP probe and a real clock, and hands off to either the terminal loop or the
web server. It is pure wiring, so, like the loops it launches, it is not under the
coverage gate; only its argument parser is unit tested.

## Using it

Start a local testnet (outside this project), then:

```bash
# Terminal dashboard (default):
swim-cluster monitor

# Browser dashboard:
swim-cluster monitor --web
# then open http://127.0.0.1:8099

# Point at a different cluster, or tune the timing:
swim-cluster monitor --state-dir /path/to/state-cluster0 --interval 0.5 --suspicion-timeout 2
```

The monitor discovers the nodes, checks each one every `--interval` seconds, and
redraws. Both views show the same thing the whole course has been building toward.

## The web view: Server-Sent Events

The browser page is a single self-contained file, `web/index.html`: HTML, CSS,
and a little JavaScript, with no framework and no external requests. It opens a
**Server-Sent Events** stream to `/events`. SSE is the right tool here: it is
one-way (server to browser), rides plain HTTP, and is built into every browser as
`EventSource`, so a page with a dozen lines of script gets live updates for free.

`web.py` runs a small threading HTTP server. It serves the page at `/`, and at
`/events` it loops: take a snapshot, shape it into JSON records with the pure
`report.to_records`, write one `data: {...}` frame, flush, sleep, repeat. The
page diffs each frame against the last to animate joins, suspicions, deaths, and
recoveries, and keeps a short event log. When the tab closes, the write fails and
the stream ends quietly.

Notice the split once more: the only real logic, turning members into records,
is in `report.py` and is unit tested; the server that streams them is a thin,
untested shell.

## The demo (the whole point)

With a `local_fast` testnet running and `swim-cluster monitor --web` open in a
browser:

1. All four nodes show green (ALIVE).
2. Stop one node, for example `pool2`, with the cluster's supervisor. Within a
   second the monitor's TCP probe fails; `pool2` turns yellow (SUSPECT).
3. After the suspicion window it turns red (DEAD), and the event log records it.
4. Restart `pool2`. The next probe succeeds, it is revived at a higher
   incarnation, and it turns green again, logged as "recovered".

That is the failure detector from chapters 02 to 04, the state machine from
chapter 01, and the visualization from chapter 08, all working together against
real processes.

## Test first (red)

`tests/test_report.py` (unit) covers the record shaping: fields, sort order, and
state names. `tests/test_cli.py` checks the argument parser: defaults, flags, and
that a command is required.

```bash
pytest tests/test_report.py tests/test_cli.py
```

The server and the loops are verified by running them (see the demo above), not
by unit tests, which is the honest place to draw the line.

## Make it pass (green)

New: `report.py` (pure, tested), `web.py` (omitted server), `cli.py` (omitted
wiring), and `web/index.html` (the browser page). `pyproject.toml` omits `web.py`
and `cli.py`. The `swim-cluster` entry point declared back in chapter 00 now
resolves to `cli:main`.

```bash
make check
swim-cluster --help
```

## What we set up in this chapter

- `src/swimcluster/report.py`: `to_records` (pure snapshot shaping).
- `src/swimcluster/web.py`: the HTTP + SSE server (omitted).
- `src/swimcluster/cli.py`: the `monitor` command (omitted).
- `web/index.html`: the self-contained browser dashboard.
- `tests/test_report.py`, `tests/test_cli.py`.

## Glossary

- **CLI**: the command-line interface, `swim-cluster monitor`.
- **Server-Sent Events (SSE)**: a one-way HTTP stream from server to browser,
  consumed with `EventSource`.
- **Self-contained page**: HTML with all its CSS and JS inline, no external
  requests.

## Commit and tag

```bash
git add .
git commit -m "feat(ch10): the monitor CLI and a live SSE web dashboard"
git tag ch10
```

Next up: [Chapter 11 - Design and tradeoffs](../11-design-and-tradeoffs/), where we
step back: what SWIM guarantees and what it does not, why Cardano uses its own
peer-to-peer stack rather than SWIM, and which of these skills transfer to
working on real Cardano infrastructure.
