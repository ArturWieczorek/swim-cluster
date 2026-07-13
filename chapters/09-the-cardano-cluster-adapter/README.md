# Chapter 09 - The Cardano cluster adapter

> Goal: stop inventing nodes. Point the failure detector at a real local Cardano
> testnet, four actual `cardano-node` processes, discover them, check whether each
> is up, and drive the same SWIM state machine from those real observations.

## From a demo to a real subject

A membership tool watching twenty fake nodes is a toy. The interesting question
is whether the machinery we built holds up against real processes with real
sockets that really crash. A local Cardano testnet is the perfect subject: it is
a handful of genuine `cardano-node` processes running on your own machine, easy
to start and, more to the point, easy to kill.

We use [cardonnay](https://pypi.org/project/cardonnay/) to run a `local_fast`
testnet. It brings up four nodes, `bft1`, `pool1`, `pool2`, and `pool3`, each
listening on its own node-to-node port and exposing a Prometheus metrics
endpoint. All their details live in a state directory on disk.

## An honest note about SWIM and Cardano

It is worth being clear, because the next chapter and chapter 11 return to it:
**Cardano nodes do not speak SWIM.** We cannot exchange SWIM pings and acks with
them. So what exactly are we reusing?

The **state machine**. The valuable, subtle part of SWIM is not the packet
format; it is the discipline of ALIVE, a *timed* SUSPECT, then DEAD, with
incarnation-based recovery, so that a brief blip does not look like a death. We
keep all of that. We simply replace SWIM's own probe (send a ping, await an ack)
with a direct observation suited to Cardano: open a TCP connection to a node's
port. Up means the handshake succeeds; down means it is refused or times out.

Because one monitor observes every node from a single vantage point, the parts of
SWIM built for a peer-to-peer world, gossip and indirect probes, are not needed
here and go unused. That is not a flaw; it is the honest consequence of the
setting. What transfers is exactly what matters: the failure-detection logic.

## Two pure pieces

`cardano.py` holds two testable pieces:

- **`discover(state_dir)`** reads the cardonnay state directory. For each
  `config-<name>.json` with a matching `cardano-node-<name>` run script, it reads
  the node-to-node host and port from the run script (`--host-addr`, `--port`)
  and the Prometheus port from the config (`PrometheusSimple <host> <port>`). Out
  comes a list of `CardanoNode`s.
- **`CardanoMonitor`** holds those nodes and a `FailureDetector`. Its `poll()`
  checks each node with an injected **prober** and reports the result:
  `report_reachable` for a node that is up, `report_unreachable` for one that is
  not, then `check()` to advance the suspicion timers. `snapshot()` polls and
  returns the current membership, which is exactly the source interface the
  dashboard consumes. A `name_of` maps an address back to a friendly name like
  `pool2`.

The detector grew two small public methods for this: `report_reachable` and
`report_unreachable`, the external-observation counterparts of a successful and a
failed probe. A recovered node is revived at a higher incarnation, so the merge
rule lets it beat the stale DEAD record, exactly the mechanism from chapter 04.

## Keeping the I/O out of the way

The one thing that truly touches the network, the TCP connect, lives on its own in
`cardano_probe.py` (`tcp_probe`, plus a `prometheus_metric` scraper the web view
uses next chapter). The monitor takes the prober as a parameter, so in tests we
pass a fake that returns whatever liveness we want, and drive the whole
suspicion-to-death sequence with a `FakeClock`. `cardano_probe.py` is excluded
from the coverage gate and checked by an integration test that probes a real
throwaway socket.

## Test first (red)

`tests/test_cardano.py` (unit) covers discovery from a temporary state directory
(including the awkward cases: a config with no run script, a run script with no
port, a missing directory, no Prometheus line) and the monitor's full lifecycle:
all up are ALIVE, a node that goes down is SUSPECT then, past the window, DEAD,
and a node that returns comes back ALIVE.

`tests/test_cardano_live.py` (integration) checks `tcp_probe` against a real
listening socket (up) and a closed port (down), no Cardano cluster required.

```bash
pytest tests/test_cardano.py
make test-integration
```

## Make it pass (green)

`cardano.py` and `cardano_probe.py` are new; the detector gains `report_reachable`
and `report_unreachable`; `pyproject.toml` omits `cardano_probe.py`.

```bash
make check
make test-integration
```

Green. The failure detector now watches real processes. Next we wire it to a live
cluster and draw it.

## What we set up in this chapter

- `src/swimcluster/cardano.py`: `CardanoNode`, `discover`, `CardanoMonitor`.
- `src/swimcluster/cardano_probe.py`: `tcp_probe`, `prometheus_metric` (omitted).
- `detector.py`: `report_reachable`, `report_unreachable`.
- `tests/test_cardano.py` (unit), `tests/test_cardano_live.py` (integration).

## Glossary

- **cardonnay**: a tool for running local Cardano testnets.
- **Node-to-node port**: the TCP port a cardano-node uses to talk to peers; our
  liveness signal.
- **Prometheus endpoint**: an HTTP page of metrics each node exposes (block
  height, uptime, and more).
- **Prober**: the injected liveness check; real in production, fake in tests.
- **Vantage point**: the single place from which the monitor observes, which is
  why gossip and indirect probes are unused here.

## Commit and tag

```bash
git add .
git commit -m "feat(ch09): discover and health-check a real local Cardano cluster"
git tag ch09
```

Next up: [Chapter 10 - The cluster monitor CLI and web view](../10-the-cluster-monitor-cli-and-web-view/),
where we tie it together: a `swim-cluster monitor` command that watches the live
testnet in your terminal, and a self-contained web page that streams the same
health to a browser.
