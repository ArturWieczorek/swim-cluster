# Chapter 12 - Publish

> Goal: finish. Confirm the whole course is green on every supported Python,
> confirm the coverage gate still holds, write the release notes, and cut version
> 0.1.0.

## What "done" means here

This is a teaching repository, so "published" means something specific: a reader
can clone it, walk the tags `ch00` through `ch12` in order, and at every step find
a working project with a green `make check` and a chapter that explains exactly
what changed. The final commit is the moment we guarantee that.

## The checks, one more time

Everything the course promised is enforced by tooling, not by trust:

- **`make lint`** (ruff): style and a set of bug-catching rules, clean across
  `src` and `tests`.
- **`make type`** (mypy, strict): every function typed, no `Any` leaking through.
- **`make test`** (pytest): the unit suite, with the coverage gate at **100
  percent** on the deterministic core. Every line of the protocol logic is
  exercised by a test.
- **`make test-integration`**: the tests that open real sockets, run real
  threads, and probe a real port. These are excluded from the gate because they
  are not deterministic, but they prove the pieces work against the real world.

The modules that only touch the outside world (`udp.py`, `agent.py`, `tui.py`,
`web.py`, `cli.py`, `cardano_probe.py`) are deliberately thin and are omitted from
the coverage gate, each with a comment in `pyproject.toml` saying why. Everything
they wire together is under the gate.

## Continuous integration

`.github/workflows/ci.yml` runs the same `make check` on Python 3.12 and 3.13 for
every push and pull request: ruff, ruff format check, mypy, and the unit tests
with the coverage gate. The integration tests are not run in CI, because a CI
runner should not depend on real sockets or a live cluster; they are for running
locally. The badge at the top of the README reflects this pipeline.

## What you built

Reading the tags in order, this is the arc:

1. A membership list with a merge rule (ch01).
2. A failure detector: direct probes (ch02), indirect probes (ch03), and a
   suspicion timer with refutation (ch04).
3. Infection-style gossip that spreads every change (ch05).
4. A real wire format and UDP transport (ch06), and a self-running agent (ch07).
5. A live terminal dashboard (ch08).
6. A Cardano adapter that discovers and health-checks a real testnet (ch09), and
   a monitor CLI with a browser view (ch10).
7. An honest account of the tradeoffs and how real Cardano networking differs
   (ch11).

That is a complete, tested, documented distributed-systems project, and a tour of
the ideas (failure detection, weak consistency, gossip, partitions) that underpin
real systems, Cardano among them.

## Cut the release

```bash
make check
make test-integration      # locally, against real sockets
git add .
git commit -m "chore(ch12): release 0.1.0, CI, and the coverage gate"
git tag ch12
git tag v0.1.0
```

## Where to go next

A few natural extensions, left as exercises:

- Add a `leave` message so a node can depart gracefully (LEFT) instead of being
  detected as DEAD.
- Persist and increase the incarnation across restarts, so a node that died and
  came back can overrule its own stale DEAD record everywhere.
- Add the "Lifeguard" refinements from later SWIM literature to cut false
  positives under load.
- Enrich the Cardano monitor with the Prometheus scraper (`prometheus_metric`),
  already present, to show each node's block height and detect a node that is up
  but stalled.

## Glossary

- **Coverage gate**: a CI rule that fails the build if tested coverage drops
  below a threshold (here, 100 percent of the core).
- **Release**: a tagged, documented snapshot (`v0.1.0`) intended for others to
  use.

That is the course. Thank you for building it.
