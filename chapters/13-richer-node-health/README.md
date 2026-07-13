# Chapter 13 - Richer node health (metrics)

> Goal: go beyond "is the port open?". Read the numbers each Cardano node
> publishes, its block height, active peers, and mempool size, show them in both
> views, and flag a node that is up but no longer making progress. All of it
> layered cleanly on top of the untouched SWIM state machine.

## Up is not the same as healthy

The failure detector answers one question: can we reach the node? That is
important, but it is a low bar. A cardano-node can be up, its port answering,
and yet be stuck: not applying new blocks, silently falling behind the chain.
Liveness alone cannot see that, because from the network the node looks fine.

This chapter adds the missing signal. Each node already publishes a page of
metrics; we read a few of the most useful ones and watch whether the node is
actually progressing.

## Do we need to enable anything? No.

A natural worry is that reading mempool size or block height needs special
tracers turned on in the node config. On a cardonnay `local_fast` node it does
not: the metrics we want are exported on the Prometheus endpoint out of the box.
Confirmed against a running node, the names are:

- `cardano_node_metrics_blockNum_int` - the current block height (chain
  progress).
- `cardano_node_metrics_epoch_int` - the current epoch.
- `cardano_node_metrics_peerSelection_ActivePeers_int` - active (hot) peer
  connections (networking health).
- `cardano_node_metrics_txsInMempool_int` - transactions waiting in the mempool
  (load and back-pressure).

The same page also carries `slotNum`, `mempoolBytes`, `txsProcessedNum`, density,
and forge/served counters, so extending this later is just a matter of reading
another line. (Epoch was added exactly that way, as a one-field change, after the
first cut of this chapter.) If a metric you want ever is missing, that is a node
tracing-config question (the node's `TraceOptions` / legacy tracers), not a
change to this project; but for the common, valuable metrics, nothing needs
enabling.

## The design: raw reading, then derived stat

Two small records keep this tidy and easy to extend (`health.py`):

- `NodeMetrics` is a **raw reading**: `block_no`, `epoch`, `peers`,
  `mempool_txs`, each optional in case the scrape failed. To add a metric later,
  you add one field here and one line where it is scraped. That is the whole
  extension cost.
- `NodeStats` is what the dashboard **shows**: those same numbers plus a derived
  `stalled` flag.

`HealthTracker` turns readings into stats. The interesting part is `stalled`. It
cannot mean "block height did not change since the last poll", because we poll
several times a second and blocks arrive every few seconds, so that would flag
every healthy node constantly. Instead the tracker remembers **when each node's
height last advanced**; a node is stalled only if its height has been frozen for
longer than `stall_after` seconds while it is still reachable. Time is injected,
so this is pure and fully unit tested with a fake clock.

Crucially, none of this touches the SWIM core. Liveness still decides ALIVE /
SUSPECT / DEAD exactly as before. `stalled` is extra colour on a node that is
technically alive, a display concern layered on top.

## Wiring it through, without changing the core

The plumbing is deliberately optional at every step, so nothing breaks if you do
not want metrics:

- `CardanoMonitor` takes an optional `metrics_reader` (a function from node to
  `NodeMetrics`) and a `stall_after`. On each `poll` it reads metrics for
  reachable nodes and forgets them for unreachable ones, exposing the result via
  `stats_of(address)`. With no reader, `stats_of` simply returns `None`.
- `Dashboard` and `report.to_records` take an optional `stats_of`. When present,
  the terminal appends `epoch E  block N  peers M  mempool T` (and a yellow
  `STALLED` tag) to each line, and the web records gain `block_no`, `epoch`,
  `peers`, `mempool_txs`, and `stalled` fields.
- `cardano_probe.node_metrics` is the real scraper: one HTTP fetch of the whole
  metrics page, parsed into the three numbers. It is injected in, so it stays out
  of the coverage gate while the tracker and shaping stay fully tested.
- The CLI gains `--stall-after` and `--no-metrics`, and wires `node_metrics` in
  by default.

Because the scraper only needs `node.host` and `node.prometheus_port`, and
nothing here assumes localhost, this works against any node you can reach, which
is exactly what the next chapter builds on to target preprod or remote relays.

## Test first (red)

`tests/test_health.py` (unit) covers the tracker: metrics pass through, a first
reading is never stalled, an advancing height stays healthy across long gaps, a
frozen height becomes stalled only after the threshold, a recovery clears it, a
missing reading is not a stall, and `forget` re-baselines a node.

`tests/test_dashboard.py` and `tests/test_report.py` gain cases for the metrics
suffix / fields (including that nothing appears without a stats source).
`tests/test_cardano.py` checks the monitor collects metrics with a fake reader,
drops them when a node goes down, and reports none without a reader.

```bash
pytest tests/test_health.py
make check
```

## See it live

With a local testnet running:

```bash
swim-cluster monitor            # terminal: block / peers / mempool per node
swim-cluster monitor --web      # browser: same, with a stalled badge
```

Each node now shows its climbing block height, its peer count, and its mempool
depth. Submit a burst of transactions and watch the mempool numbers move.

## What we set up in this chapter

- `src/swimcluster/health.py`: `NodeMetrics`, `NodeStats`, `HealthTracker`.
- `cardano.py`: optional `metrics_reader` / `stall_after` / `stats_of` on the
  monitor.
- `cardano_probe.py`: `node_metrics` (one-scrape read of the three metrics).
- `dashboard.py`, `report.py`, `tui.py`, `web.py`, `web/index.html`: optional
  metrics display.
- `cli.py`: `--stall-after`, `--no-metrics`.
- `tests/test_health.py`, plus additions to dashboard, report, and cardano tests.

## Glossary

- **Prometheus endpoint**: the HTTP page of metrics a node exposes.
- **Block height**: the number of blocks the node has applied; the headline
  progress metric.
- **Mempool**: the pool of transactions a node has accepted but not yet put in a
  block.
- **Stalled**: reachable, but block height frozen past a threshold; up but not
  progressing.

## Commit and tag

```bash
git add .
git commit -m "feat(ch13): richer node health - block height, peers, and mempool"
git tag ch13
```
