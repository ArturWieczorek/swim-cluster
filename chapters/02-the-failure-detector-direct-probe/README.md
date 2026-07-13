# Chapter 02 - The failure detector: direct probe

> Goal: make nodes actually check on each other. Once per period, ping one peer
> and wait for a reply. If the reply comes, the peer is alive; if it does not, we
> mark the peer suspect. Along the way we meet the two fakes, a clock and a
> transport, that let us test a network protocol without a network.

## The core loop

SWIM's failure detector runs the same short loop forever, once per **protocol
period** (a fixed interval, say one second):

```
   every period:
     1. pick one peer, at random-ish
     2. send it a Ping
     3. start a timer (the "probe timeout")
     4. got an Ack before the timer fires?  -> the peer is alive
        timer fired with no Ack?            -> the peer failed; mark it SUSPECT
```

That is it. Notice what it does **not** do: it does not ping everyone. Each node
pings exactly one peer per period. That single choice is why SWIM scales: adding
more nodes does not make any one node work harder.

Why "SUSPECT" and not "DEAD"? Because a missed reply is not proof of death. The
packet could have been dropped; the peer could be briefly busy. SUSPECT is the
honest label for "I have doubts". Chapters 03 and 04 will give the peer every
chance to clear its name before we write it off. For now, a failed direct probe
lands the peer in SUSPECT, and that is a visible, testable outcome.

## The two fakes: testing time and the network

A failure detector is defined by timing: wait *this long*, then act. If our tests
used the real clock and real sockets, they would be slow, flaky, and hard to
reason about. So the detector depends on two small interfaces we can fake:

- **`Clock`** (`clock.py`). The detector never calls `time`. It asks a clock for
  `now()`. In production that is `MonotonicClock`. In tests it is `FakeClock`,
  which only moves when we call `advance(seconds)`. A probe times out precisely
  when we say so.
- **`Transport`** (`transport.py`). The detector never touches a socket. It calls
  `transport.send(dest, message)`. In tests that is `FakeTransport`, which just
  records what was sent so we can assert on it. The real socket arrives in
  chapter 06.

This pattern, injecting your dependencies rather than reaching for globals, is
the reason the whole protocol core can be tested in milliseconds and with total
certainty. It is worth internalizing.

## Three small methods

The detector splits its work into three methods so that both the tests and the
future running agent can drive it one step at a time:

- `tick()` starts a new period: first it resolves whatever happened last period,
  then it picks a target and sends a `Ping`.
- `check()` looks at the in-flight probe and, if its deadline has passed with no
  ack, declares the target SUSPECT.
- `receive(message)` handles an incoming message: a `Ping` is answered with an
  `Ack`; an `Ack` that matches our outstanding probe marks it satisfied.

Splitting `tick` from `check` matters more than it looks. In chapter 03 the
timeout handling grows a second stage (indirect probes), and having `check` as
its own method is what makes that clean.

## Whom do we probe, and in what order?

Not purely at random. We keep a queue of peers, shuffled once; we probe them one
per period; and when the queue empties, we reshuffle and go again. This
"round-robin over a randomized order" guarantees every peer is checked once per
round (no one is unlucky enough to be ignored for long) while keeping the order
unpredictable. `_next_target()` also quietly drops any peer that has since become
DEAD or LEFT, so we never waste a probe on a corpse.

## Test first (red)

Open `tests/test_detector.py`. The tests describe the loop precisely:

- `tick()` sends a `Ping` to a peer; with no peers it does nothing.
- An `Ack` that arrives before the deadline keeps the peer ALIVE.
- No `Ack` by the deadline marks the peer SUSPECT, whether we notice via an
  explicit `check()` or at the start of the next `tick()`.
- An `Ack` carrying the wrong sequence number does not count.
- A `Ping` is answered with an `Ack` addressed to its sender.
- Over a round, every peer is probed once before any repeat, and a peer that
  dies mid-round is dropped from the queue.

`tests/test_clock.py` pins down the fake and real clocks as well.

Run them and watch them fail, because the detector does not exist yet:

```bash
pytest tests/test_detector.py
# ModuleNotFoundError: No module named 'swimcluster.detector'
```

## Make it pass (green)

Read `src/swimcluster/detector.py`, then `messages.py`, `clock.py`, and
`transport.py`. The detector holds a little `_Probe` record for the probe in
flight (its sequence number, target, deadline, and whether it was acked), plus
the shuffled `_order` queue. Everything else is the three methods above.

```bash
make test
make check
```

Green. Nodes now watch each other, and a silent peer becomes SUSPECT.

## What we set up in this chapter

- `src/swimcluster/clock.py`: `Clock`, `MonotonicClock`, `FakeClock`.
- `src/swimcluster/messages.py`: `Ping`, `Ack`, and the `Message` union.
- `src/swimcluster/transport.py`: the `Transport` protocol.
- `src/swimcluster/detector.py`: `FailureDetector` with `tick`, `check`,
  `receive`, round-robin target selection, and direct-probe suspicion.
- `tests/support.py`: `FakeTransport` and builders shared by later chapters.

## Glossary

- **Protocol period**: the fixed interval between the start of one probe and the
  next.
- **Direct probe**: pinging a peer yourself and waiting for its ack.
- **Probe timeout**: how long you wait for that ack before giving up.
- **Dependency injection**: passing in collaborators (clock, transport) so they
  can be swapped for fakes in tests.
- **Round-robin**: cycling through every peer once before repeating.

## Commit and tag

```bash
git add .
git commit -m "feat(ch02): the direct-probe failure detector, with fake clock and transport"
git tag ch02
```

Next up: [Chapter 03 - Indirect probes (ping-req)](../03-indirect-probes-ping-req/),
where a peer that fails to answer us directly gets a second chance through other
peers, so a single dropped packet cannot condemn it.
