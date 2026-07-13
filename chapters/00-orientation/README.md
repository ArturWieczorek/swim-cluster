# Chapter 00 - Orientation

> Goal: understand what we are building, get the project running on your machine,
> and see a green test. No protocol code yet. We are laying the foundation.

## The problem: who is still alive?

Picture a handful of machines that cooperate: a database with several replicas,
a cache spread over many boxes, or the peers behind a blockchain. Each one needs
a rough answer to a simple question, updated constantly:

```
"Which of my fellow nodes are still up right now?"
```

This is harder than it looks. A node can crash. A network can drop the exact
packet that carried your question. A machine can be alive but so busy that it
answers late. From the outside, "crashed", "unreachable", and "slow" look
identical: you sent something and heard nothing back. Decide too quickly and you
declare healthy nodes dead. Decide too slowly and the cluster keeps sending work
to a corpse.

## The idea: SWIM

**SWIM** stands for **Scalable Weakly-consistent Infection-style process Group
Membership**. It is a protocol from a 2002 research paper, and its name is a
precise description of how it works:

- **Scalable**: the work each node does stays roughly constant no matter how big
  the cluster grows. A node does not ping everyone; it pings one peer per round.
- **Weakly-consistent**: no node ever knows the perfect, instantaneous truth.
  Every node has a slightly stale, slightly different picture, and that is fine.
  The pictures converge quickly.
- **Infection-style**: news about a member (it joined, it is suspected, it died)
  spreads the way a rumor or an infection does. Each node that learns something
  passes it along to a few others, piggybacked on messages it was already
  sending. This is also called **gossip** or **anti-entropy**.
- **Membership**: the whole point is maintaining the list of who is in the group.

We will build every one of those words into working, tested code.

## Where you meet this idea

- Databases like Cassandra and ScyllaDB use SWIM-style gossip to track which
  nodes are up.
- Service meshes and orchestration tools use membership and failure detection to
  route around dead instances.
- Blockchains, including Cardano, live and die by peer discovery and failure
  detection, though, as we will see in chapter 11, Cardano uses its own protocol
  rather than SWIM.

It is infrastructure that quietly decides whether a distributed system stays up,
and most developers have never looked inside one. We are going to look inside.

## Why this project is a good teacher

- It is small enough to hold in your head, but it touches the real topics:
  unreliable networks, timeouts, randomness, eventual consistency, and gossip.
- Every rule has a visible payoff. You will watch a node you kill turn red in a
  live dashboard, then watch it come back to life when you restart it.
- The hard, subtle parts (why we suspect before we condemn, why a node needs a
  version number to defend itself, how a rumor reaches everyone without a
  broadcast) are exactly the parts that make membership feel like magic. We
  demystify them one test at a time.

## What you will build (the whole course)

By the end you will have:

- A membership list with states (alive, suspect, dead, left) and incarnation
  numbers, plus the rule for merging two versions of the truth.
- A failure detector that probes one random peer per period, directly and then
  indirectly through other peers.
- A suspicion mechanism with a timer, and the refutation trick a node uses to
  clear its own name.
- Infection-style gossip that spreads every change by piggybacking it on probes.
- A real UDP transport, a running agent, and a live terminal dashboard.
- A **Cardano cluster monitor**: point the whole thing at a real local Cardano
  testnet and watch its four nodes' health live, in the terminal and a browser.

## How this course works

- **One chapter per git tag.** This chapter is tag `ch00`. You can always jump to
  a chapter's exact state with `git checkout ch05`, for example.
- **Test-driven development (TDD).** In each chapter we write a failing test that
  describes what we want, watch it fail (red), write just enough code to pass it
  (green), and then tidy up. Tests are how we know the rules are correct without
  standing up a real cluster every time.
- **Green before we move on.** A chapter is only done when `make check` passes:
  the linter, the type checker, and the tests all agree.

If any of those tools are new to you, do not worry. You will meet them one at a
time, and each one earns its place.

## Do this now

### 1. Get the tools

You need Python 3.12 or newer. Check with:

```bash
python3 --version
```

Create an isolated environment so this project's packages do not mix with the
rest of your system, then install the project:

```bash
python3 -m venv .venv
source .venv/bin/activate
make install        # installs the package plus dev tools (pytest, ruff, mypy)
```

### 2. Look around

```
swim-cluster/
  pyproject.toml            project metadata and tool settings, all in one file
  Makefile                  short commands: make test, make lint, make check
  .pre-commit-config.yaml   checks that run automatically before each commit
  src/swimcluster/          the package we will grow, roughly one module per chapter
  tests/                    our tests, one file per module
  chapters/                 this course
```

Open `pyproject.toml` and skim it. You do not need to understand every line yet.
Notice three tool sections: `[tool.ruff]` (style and lint), `[tool.mypy]` (type
checking), and `[tool.pytest.ini_options]` (how tests run). Notice too that
`dependencies` is empty: the whole course runs on the standard library.

### 3. See green

Run the test suite:

```bash
make test
```

You should see one passing test, `test_package_imports_and_has_a_version`. That
test does almost nothing on purpose. Its job is to prove the harness works:
pytest can find our package and run a test. From here on, every chapter starts
from a green suite and keeps it green.

Now run the full check the way our CI will:

```bash
make check
```

Lint, types, and tests should all pass. That is the state every chapter must
return to.

## What we set up in this chapter

- `src/` layout with the package `swimcluster` (chapter modules go here).
- `pyproject.toml` wiring up ruff, mypy (strict), and pytest with a 100 percent
  coverage gate on the deterministic core.
- A `Makefile` so the commands are short and consistent.
- Pre-commit hooks so mistakes are caught before they land.
- A CI workflow that runs the same `make check` on Python 3.12 and 3.13.
- One smoke test in `tests/test_smoke.py`.

## Glossary

- **Membership**: the set of nodes currently considered part of the group.
- **Failure detector**: the part that decides whether a node is up or down.
- **SWIM**: the membership protocol we are building, from a 2002 paper.
- **Gossip / anti-entropy / infection-style**: spreading updates node to node,
  a few at a time, until everyone has heard.
- **Weak consistency**: nodes may briefly disagree, but they converge.
- **Incarnation number**: a per-node version used to settle disagreements.
- **TDD**: test-driven development. Write the test first, then the code.
- **Linter / type checker**: tools (ruff, mypy) that catch mistakes before you run.
- **Git tag**: a named bookmark on a commit. Each chapter has one.

## Commit and tag

```bash
git add .
git commit -m "chore(ch00): project scaffold, tooling, and a smoke test"
git tag ch00
```

Next up: [Chapter 01 - Members and the membership list](../01-members-and-the-membership-list/),
where we write our first real code and let a failing test lead the way.
