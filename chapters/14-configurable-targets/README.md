# Chapter 14 - Configurable targets

> Goal: stop being tied to the local testnet. Let the monitor watch any nodes you
> can reach, named explicitly on the command line or listed in a file, so the same
> tool can point at preprod or a set of remote relays, not just a cardonnay
> cluster on disk.

## The tool was never really local-only

It is worth noticing what did *not* need to change in this chapter. The whole
engine, `CardanoMonitor`, `CardanoNode`, the TCP probe, and the metrics scraper,
only ever used a node's `host` and ports. Nothing in them assumed localhost or a
cardonnay layout. The single local-specific piece was `discover(state_dir)`,
which reads cardonnay's files off disk.

So making the tool target preprod is not a rewrite; it is just a **second way to
build the node list**. That is a nice property to have arrived at by accident: a
clean separation between "how do I find the nodes" and "how do I watch them" was
there all along, and now we exploit it.

## A node spec

We add a small string format for naming a node directly:

```
name=host:port[:prometheus_port]
```

For example:

```
bft1=127.0.0.1:3001:12798      # with a Prometheus port, so metrics show
relay2=preprod-relay.example:3001   # no Prometheus port, so metrics stay blank
```

`parse_node_spec` turns one such string into a `CardanoNode`, and
`parse_nodes_file` reads a whole file of them, one per line, ignoring blanks and
`#` comments. Both are pure functions with careful, friendly errors (a missing
`=`, an empty host, the wrong number of colons, a non-numeric port), and both are
fully unit tested. The Prometheus port is optional: without it, that node's block
height, peers, and mempool are simply left blank, while liveness (the TCP probe)
still works. That matters in the real world, where a public relay exposes its
node-to-node port but almost never its metrics endpoint.

## Wiring it into the CLI

The `monitor` command gains two options:

- `--node NAME=HOST:PORT[:PROMPORT]`, repeatable, to name nodes directly.
- `--nodes-file PATH`, to read a list of specs from a file.

The rule is simple: if you name any nodes explicitly (by either flag), the
monitor watches exactly those; otherwise it falls back to discovering a local
cardonnay cluster from `--state-dir`, exactly as before. So nothing changes for
the local workflow, and the remote workflow is one flag away.

```bash
# Local, as before:
swim-cluster monitor

# Two preprod relays, block height and peers where metrics are reachable:
swim-cluster monitor \
  --node relay1=1.2.3.4:3001:12798 \
  --node relay2=5.6.7.8:3001

# Or from a file:
swim-cluster monitor --nodes-file relays.txt --web
```

A bad spec, or an unreadable file, produces a clear message and a non-zero exit
rather than a stack trace.

## A note on remote reality

Two honest caveats when pointing at real remote nodes:

- **Liveness is a TCP connect** to the node-to-node port. On a public relay that
  port is open to the world, so this works. It tells you the relay is accepting
  connections, not that it is fully healthy, which is exactly the ALIVE-versus-
  stalled distinction chapter 13 drew.
- **Metrics need the Prometheus port**, which operators almost never expose
  publicly (and should not). So against remote relays you will usually see
  liveness and suspicion working, with the metrics columns blank. Against your
  own nodes, or over an SSH tunnel, you get the full picture.

One behaviour worth calling out, because it only surfaces with explicit targets:
a node you named that is **down from the very first check** must still be shown,
marching to DEAD, rather than silently missing. With discovery this never came up
(discovered nodes are running), so the monitor now seeds any configured node that
has never once been reachable as SUSPECT, and the ordinary suspicion timer carries
it to DEAD. A relay you asked to watch is always on screen, alive or not.

## Test first (red)

`tests/test_cardano.py` gains `TestNodeSpecs`: a full spec with a Prometheus
port, one without, and every malformed case (no `=`, empty name, missing host,
wrong shape, non-numeric port), plus a file that mixes specs, blanks, and
comments. `tests/test_cli.py` checks the new flags parse and collect correctly.

```bash
pytest tests/test_cardano.py tests/test_cli.py
```

## Make it pass (green)

`parse_node_spec` and `parse_nodes_file` are new in `cardano.py` (pure, tested).
The CLI gains `--node` / `--nodes-file` and a small `_resolve_nodes` that chooses
explicit specs over discovery.

```bash
make check
swim-cluster monitor --node demo=127.0.0.1:3001 --help
```

## What we set up in this chapter

- `cardano.py`: `parse_node_spec`, `parse_nodes_file` (and a `_parse_port` helper).
- `cli.py`: `--node`, `--nodes-file`, and `_resolve_nodes`.
- `tests/test_cardano.py`, `tests/test_cli.py`: specs, files, and flags.

## Glossary

- **Node spec**: the `name=host:port[:prometheus_port]` string naming a node.
- **Discovery vs explicit targets**: reading nodes from a cardonnay directory
  versus naming them yourself.
- **Preprod**: a public Cardano test network, a realistic remote target.

## Commit and tag

```bash
git add .
git commit -m "feat(ch14): configurable targets - watch preprod or remote relays"
git tag ch14
```
