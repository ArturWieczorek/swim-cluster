# Chapter 01 - Members and the membership list

> Goal: write our first real code. Model a member of the cluster, and the list
> each node keeps of all the members it knows. Nail down the one rule that
> decides, when two nodes disagree, whose version of the truth wins. We do it
> test-first.

## Why start here?

SWIM is a protocol for keeping a **list** in sync across many machines: the list
of who is in the group. Before we can send a single message, we need to answer
two questions about that list:

1. What does one entry look like?
2. When two copies of the list disagree, how do we reconcile them?

Get the second answer wrong and the whole system misbehaves in ways that are
maddening to debug: a dead node flickers back to life, or a healthy node can
never clear its name. So we start with the data and the merge rule, and we make
them boringly correct before anything touches a network.

## A member has a state and a version

Each entry in the list is a `Member`. It has three fields:

- **address**: where the member can be reached, a `(host, port)` pair. This is
  also its identity. Two records are about the same member if their addresses
  match.
- **state**: one of `ALIVE`, `SUSPECT`, `DEAD`, or `LEFT`.
- **incarnation**: a version number.

The states form a little ladder from healthy to gone:

```
   ALIVE  ---->  SUSPECT  ---->  DEAD
   (fine)        (in doubt)      (written off)

   LEFT = a clean, voluntary exit (as final as DEAD)
```

The **incarnation number** is the clever part, and it is worth slowing down for.
It is a version that belongs to the member itself, and only the member is
allowed to raise it. Think of it as the member saying "this is the fourth time I
am telling you about myself; ignore anything you heard from an earlier me." In
chapter 04 we will see a node bump its own incarnation to refute a rumor that it
has failed. For now, just know the number exists and that bigger means newer.

## The merge rule

News about a member arrives from all over the cluster, out of order and stale.
When a piece of news arrives about a member we already know, we apply one rule to
decide whether to keep our record or replace it:

```
   incoming news vs what we have:

   1. higher incarnation?            -> the news wins
   2. same incarnation, worse state? -> the news wins   (ALIVE < SUSPECT < DEAD)
   3. otherwise                       -> the news is stale, keep what we have
```

That is the whole rule. Rule 1 lets a member override old gossip about itself by
speaking up with a higher version. Rule 2 breaks ties at the same version by
believing the more alarming report, which is the safe direction: a suspicion
should not be erased by a simultaneous "still alive" carrying the same version
number. `LEFT` sits at the same level of finality as `DEAD`.

The method `Member.supersedes` is this rule in code, and `Membership.apply` uses
it. Notice what `apply` returns: the new record **when the update actually
changed something**, or `None` when the news was stale. That "was this news?"
answer is not decoration. In chapter 05 it becomes the trigger for gossip: we
only bother spreading things we just learned.

## Test first (red)

Open `tests/test_membership.py`. Notice what the tests pin down before the
merge logic is trusted:

- A fresh `Membership(me)` contains exactly one member: `me`, ALIVE, at
  incarnation 0.
- A brand new member is added, and `apply` returns it.
- A higher incarnation wins; a lower one is ignored.
- At equal incarnation, `SUSPECT` beats `ALIVE`, and `DEAD` beats both. The
  reverse (a stale `ALIVE` arriving after a `SUSPECT`) is ignored.
- `DEAD` and `LEFT` are terminal: only a strictly higher incarnation can revive
  a member, which models a node restarting and rejoining.
- `alive_others()` returns the peers worth probing: not us, not the gone.

Run them and watch them fail, because the module does not exist yet:

```bash
pytest tests/test_membership.py
# ModuleNotFoundError: No module named 'swimcluster.membership'
```

A failing test you expected to fail is good news. The test is real and running.

## Make it pass (green)

Now read `src/swimcluster/membership.py`. There is not much to it, and that is
the point:

- `MemberState` is an enum of the four states, and a small `_SEVERITY` table
  ranks them for rule 2.
- `Member` is a frozen dataclass. Frozen means immutable: to change a member you
  replace its record, you never edit one in place. That keeps the merge honest.
- `Member.supersedes(other)` is the three-line merge rule.
- `Membership` holds a dictionary from address to `Member`, seeds itself with
  `me`, and exposes `get`, `members` (sorted, so output is deterministic),
  `alive_others`, and `apply`.

Run the suite and the full check:

```bash
make test
make check
```

Green again. We have a correct, well tested membership list and the one rule the
rest of the protocol leans on.

## What we set up in this chapter

- `src/swimcluster/membership.py`: `Address`, `MemberState`, `Member`, and
  `Membership`.
- `tests/test_membership.py`: the merge rule, exhaustively.

## Glossary

- **Member**: one node as seen from here (address, state, incarnation).
- **State**: ALIVE, SUSPECT, DEAD, or LEFT.
- **Incarnation number**: a per-member version, raised only by the member itself,
  used to settle disagreements. Bigger is newer.
- **Merge / reconcile**: deciding whose record wins when two views disagree.
- **Frozen dataclass**: an immutable record; you replace it rather than edit it.
- **Terminal state**: DEAD or LEFT, undone only by a higher incarnation.

## Commit and tag

```bash
git add .
git commit -m "feat(ch01): the membership list and its merge rule"
git tag ch01
```

Next up: [Chapter 02 - The failure detector: direct probe](../02-the-failure-detector-direct-probe/),
where members start pinging each other and we meet the fake clock and fake
transport that let us test a network protocol without a network.
