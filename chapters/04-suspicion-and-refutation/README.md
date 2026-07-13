# Chapter 04 - Suspicion and refutation

> Goal: turn SUSPECT from a verdict into a fair trial. A suspected node gets a
> fixed window to clear its name; if it does not, it is declared DEAD. And a node
> that hears it has been suspected can defend itself by raising its incarnation.

## Suspicion is a timer, not a verdict

Until now, SUSPECT was where a node's story ended. That is still too harsh. Even
after a direct probe and `k` indirect probes all fail, there is a slim chance the
node is fine and simply unreachable from everyone for a moment. So SWIM does not
condemn immediately. It starts a clock.

```
   ALIVE  --probes fail-->  SUSPECT  --- suspicion_timeout passes --->  DEAD
                               |
                               |  ALIVE at a higher incarnation arrives
                               v
                             ALIVE   (the timer is cancelled)
```

When we mark a node SUSPECT, we record a deadline: `now + suspicion_timeout`.
Every time the clock advances, `_promote_expired_suspects()` checks the suspects.
Any that are still suspected past their deadline are declared DEAD. Any that have
recovered in the meantime are simply forgotten. This window is the last chance
for good news to arrive before we write the node off.

## Refutation: how a node clears its own name

Here is the scenario suspicion is designed for. Node A has a slow moment, so B
suspects it and tells the cluster. But A is perfectly healthy. How does A undo
the rumor?

It cannot just say "no I am not", because its "I am alive" would carry the same
incarnation as the suspicion, and by our merge rule (chapter 01) SUSPECT wins
ties. A needs to speak **louder**, and the incarnation number is its volume knob.

When A learns it is suspected (or even declared dead), it **refutes**: it raises
its own incarnation to one above the bad news and re-announces itself ALIVE.
Now A's message carries a strictly higher incarnation, so by rule 1 of the merge
it wins everywhere, and the suspicion evaporates.

```
   B gossips:  SUSPECT A (incarnation 4)
   A hears it, and fires back:  ALIVE A (incarnation 5)
   everyone: 5 > 4, so A is alive. Case closed.
```

The rule that only a node may raise its own incarnation is what makes this safe.
No one else can inflate A's version, so A always has the last word about itself.

## One entry point for all incoming news: `handle_update`

We add a single method, `handle_update`, that every piece of membership news
flows through, whether it came from a probe, from a peer, or (starting in the
next chapter) from gossip. It does one of two things:

- **News about us**: hand it to `_maybe_refute`. If it is bad (SUSPECT or DEAD)
  and not stale, we refute it and return the louder ALIVE. Good news about
  ourselves from someone else is ignored, because no one else gets to set our
  incarnation.
- **News about anyone else**: merge it with the usual rule. If the result is a
  fresh SUSPECT, start a suspicion timer; if it is a recovery or a death, cancel
  any timer. Return whatever is now current, which the next chapter will gossip.

`handle_update` returns the record worth passing on, or `None` if the news was
stale. That return value is, again, the trigger for gossip in chapter 05.

## Test first (red)

Open `tests/test_suspicion.py`:

- A suspect that is never refuted becomes DEAD exactly when its timeout elapses,
  not before.
- A suspect that is refuted (an ALIVE at a higher incarnation) survives forever.
- Hearing a suspicion about a peer starts a timer that kills it; hearing a
  recovery cancels the timer.
- Being suspected, or declared dead, makes us bump our incarnation and re-declare
  ALIVE. Stale bad news about us needs no reply. Good news about us from others is
  ignored.
- A probe that times out on a peer we already know is DEAD does not drag it back
  to SUSPECT.

```bash
pytest tests/test_suspicion.py
```

## Make it pass (green)

The detector gains a `suspicion_timeout`, a `_suspects` dictionary of deadlines,
`_promote_expired_suspects()` (now called from `check()`), and the
`handle_update` / `_maybe_refute` pair. `_suspect` now records a deadline when it
fires.

```bash
make check
```

Green. Failure detection is now complete as a piece of local logic: a node is
suspected, given a fair window, and either clears its name or dies.

## What we set up in this chapter

- `detector.py`: `suspicion_timeout`, the `_suspects` timers,
  `_promote_expired_suspects`, `handle_update`, and `_maybe_refute`.
- `tests/test_suspicion.py`: the timer, refutation, and learning about others.

## Glossary

- **Suspicion timeout**: the window a suspected node has to clear its name before
  it is declared DEAD.
- **Refutation**: a node raising its own incarnation to overrule a false rumor
  that it has failed.
- **Incarnation as a tiebreaker**: since SUSPECT beats ALIVE at equal
  incarnation, a node must raise its incarnation to be believed alive again.

## Commit and tag

```bash
git add .
git commit -m "feat(ch04): the suspicion timer and incarnation-based refutation"
git tag ch04
```

Next up: [Chapter 05 - Infection-style dissemination (gossip)](../05-infection-style-dissemination-gossip/),
where all this news actually starts to travel: we piggyback membership updates on
the probes so the whole cluster learns, without a single broadcast.
