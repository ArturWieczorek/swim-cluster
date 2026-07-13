# Chapter 08 - Live terminal visualization

> Goal: see the cluster. Build a dashboard that draws every member in colour and
> keeps a running log of the moments that matter: a node joined, was suspected,
> died, or came back. Watching the protocol work is the fastest way to understand
> it, and it is the payoff the next two chapters build on.

## Why a visualization earns its place

You can read the tests and believe the protocol works. But there is a different
kind of understanding that only comes from watching a node turn yellow, then red,
then green again as you kill and restart it. The dashboard turns the abstract
state machine into something you can point at. It is also the whole point of the
Cardano monitor coming up: the same dashboard, pointed at real nodes.

## Two parts, split the usual way

Drawing a live screen is two jobs, and we separate them for the same reason we
separated the wire format from the socket:

- **The pure part** (`events.py` and `dashboard.py`): given a membership
  snapshot, produce the text to show. No screen, no clock, no loop. Fully unit
  tested, under the coverage gate.
- **The live part** (`tui.py`): clear the screen, print the frame, sleep, repeat,
  until Ctrl-C. This is untestable timer-and-terminal glue, so it is omitted from
  the gate, exactly like the socket transport and the agent.

## Events: what changed since last time

The current state of the cluster is just the membership list. The *log* needs
something more: the moments of change. We get them by comparing two consecutive
snapshots. `events.diff(old, new)` returns an `Event` for each member that is new
(`joined`) or that changed state (`suspected`, `recovered`, `died`, `left`). A
member that did not change produces nothing. It is a tiny pure function, and the
tests pin down every transition.

## The dashboard

`Dashboard` is a small stateful object that remembers the last snapshot and a
bounded log of recent events. Its two methods are all you need:

- `update(members)` diffs against the previous snapshot, appends any events to
  the log, stores the new snapshot, and returns the new events.
- `render()` builds one frame: a title, a table of members with each state shown
  in colour (green ALIVE, yellow SUSPECT, red DEAD, grey LEFT), a one-line
  summary of counts, and the recent-events log.

```
   SWIM cluster
   ============

     bft1   ALIVE    inc 0
     pool1  ALIVE    inc 0
     pool2  SUSPECT  inc 0
     pool3  ALIVE    inc 0

     3 alive, 1 suspect, 0 dead, 0 left

   recent:
     pool2 suspected (inc 0)
```

One thoughtful touch: `Dashboard` takes an optional `name_of` function that maps
an address to a friendly name. On a generic cluster it shows `127.0.0.1:23010`;
in the Cardano monitor (chapter 09) it will show `pool2`. The renderer does not
care which, which is why the same dashboard serves both.

## The live loop

`tui.run(source, ...)` is the shell. A "source" is anything with a `snapshot()`
method returning the current members, which is exactly what `SwimAgent` provides
(and what the Cardano adapter will provide next). The loop reads a snapshot,
feeds it to the dashboard, clears the screen with an ANSI escape, prints the
frame, sleeps, and goes again until you press Ctrl-C. That is the entire live
part, and it is deliberately trivial.

## Test first (red)

`tests/test_events.py` covers the diff: joins, no-change, and every transition.
`tests/test_dashboard.py` covers rendering with colour off: the member table, the
summary counts, the running log (including that it is bounded), and the
friendly-name hook. Colour is checked separately with a tiny `colorize` test.

```bash
pytest tests/test_events.py tests/test_dashboard.py
```

## Try it by hand

Once the CLI arrives in chapter 10 you can watch a real cluster. For now you can
drive the dashboard from a Python shell against a small live cluster of agents
(see chapter 07), or simply trust the tests: the rendering is pure, so what the
tests assert is exactly what the screen shows.

## Make it pass (green)

`events.py`, `dashboard.py`, and `tui.py` are new. `pyproject.toml` omits
`tui.py` from the gate.

```bash
make check
```

Green. We can now see the cluster. Next we point it at a real one.

## What we set up in this chapter

- `src/swimcluster/events.py`: `Event` and `diff`.
- `src/swimcluster/dashboard.py`: `Dashboard` and `colorize` (pure rendering).
- `src/swimcluster/tui.py`: the live redraw loop (omitted from the gate).
- `tests/test_events.py`, `tests/test_dashboard.py`.

## Glossary

- **Event**: a notable change (join, suspect, recover, die, leave).
- **Diffing snapshots**: computing events by comparing before and after.
- **Frame**: one rendered screen of text.
- **ANSI escape codes**: the control sequences that colour text and clear the
  screen in a terminal.

## Commit and tag

```bash
git add .
git commit -m "feat(ch08): a live terminal dashboard for the cluster"
git tag ch08
```

Next up: [Chapter 09 - The Cardano cluster adapter](../09-the-cardano-cluster-adapter/),
where we stop inventing nodes and point the failure detector at a real local
Cardano testnet: four `cardano-node` processes, discovered and health-checked for
real.
