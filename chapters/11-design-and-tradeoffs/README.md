# Chapter 11 - Design and tradeoffs

> Goal: step back from the code and think. What does SWIM actually guarantee, and
> what does it deliberately not? What are the knobs, and what do they trade
> against each other? And the question this whole project builds toward: how does
> real Cardano networking compare, and why does it not use SWIM?

No code this chapter. Just the understanding that turns a working implementation
into real knowledge.

## What SWIM guarantees, and what it does not

SWIM is a **failure detector** and a **membership** protocol. It is worth being
precise about what those words promise.

**It does guarantee**, with high probability and low, near-constant cost per
node:

- **Completeness**: a node that truly fails will eventually be detected by the
  others. The probe-and-suspect loop does not give up on a silent node.
- **Fast, bounded detection**: because each node probes one peer per period and
  suspicion has a fixed timeout, the time to detect a failure is bounded and
  tunable, independent of cluster size.
- **Eventual agreement**: through gossip, every node's membership list converges
  to the same picture, given enough rounds and no permanent partition.

**It does not guarantee**:

- **Strong consistency**. At any instant, two nodes may disagree about who is
  alive. SWIM is *weakly* consistent on purpose (the W in its name). If you need
  every node to agree at every moment, you need consensus (Raft, Paxos), which is
  far more expensive.
- **No false positives**. A node that is merely slow, or briefly partitioned, can
  be wrongly suspected. Indirect probes and the suspicion window make this rare,
  but nothing makes it impossible. SWIM chooses to sometimes be wrong quickly
  rather than always be right slowly.
- **Anything during a partition**. If the network splits, each side detects the
  other as dead. SWIM has no way to tell "they are gone" from "we cannot reach
  them", because from the inside those are identical.

## The central tradeoff: accuracy against speed

Every failure detector lives on one dial: how long do you wait before deciding a
node is dead?

```
   wait longer   ->  fewer false positives, slower detection
   wait shorter  ->  faster detection, more false positives
```

Our knobs sit on exactly this dial:

- **`period`**: how often each node probes. Shorter means faster detection and
  more traffic.
- **`probe_timeout`**: how long to wait for a direct ack before asking for help.
  Too short and healthy-but-slow nodes trigger indirect probes constantly.
- **`indirect_probes` (k)**: more helpers means fewer false positives (a node
  must be unreachable from more places to be suspected), at the cost of more
  messages when something looks wrong.
- **`suspicion_timeout`**: the grace period before SUSPECT becomes DEAD. This is
  the single biggest lever on false positives. Real SWIM scales it with the log
  of the cluster size, because in a bigger cluster a refutation has further to
  travel.

There is no universally correct setting. A cluster on a reliable LAN can be
aggressive; one spread across a flaky wide-area network must be patient.

## Why the incarnation number matters so much

It is worth restating the cleverest idea in the protocol. Without incarnation
numbers, a wrongly-suspected node could never win the argument: its "I am alive"
would tie with the "it is suspect", and ties have to break *somehow*. By letting
only a node raise its own incarnation, SWIM gives every node the last word about
itself. That one integer is what makes suspicion safe: being suspected is
recoverable, not a death sentence.

## Cardano: a real distributed system that does not use SWIM

This project pointed SWIM at a real Cardano testnet, so the honest question is:
is this how Cardano actually works? No. Cardano nodes do not run SWIM. They have
their own networking stack, designed for a different and harder problem, and it
is worth understanding the difference.

SWIM is built for a **cooperative** cluster: a set of machines run by one
operator, all trusting each other, where the only question is who is up. A public
blockchain is **adversarial and open**: anyone can run a node, some are hostile,
and no one is in charge. That changes the requirements completely.

Cardano's networking (the "P2P" stack and the Ouroboros diffusion layer) includes
pieces with no SWIM equivalent:

- **A peer-selection governor**: each node actively manages *which* peers to
  connect to, balancing several classes of peer, rather than trying to track
  every member of the network. There is no global membership list to maintain,
  and there could not be one; the network is too large and too fluid.
- **Root, local-root, and ledger peers**: nodes bootstrap from configured root
  peers, keep a set of operator-pinned local roots, and, uniquely, discover more
  peers *from the blockchain itself* (stake pools register their relays on
  chain). The ledger is the peer directory.
- **Ouroboros mini-protocols**: block and transaction propagation run over
  purpose-built protocols (chain-sync, block-fetch, tx-submission) with
  back-pressure and fairness, because the payload is consensus-critical and the
  senders may be adversarial. SWIM only ever carries tiny membership updates.
- **Connection management over TCP**: Cardano multiplexes these protocols over
  managed, long-lived TCP connections, not fire-and-forget UDP datagrams.

In short, Cardano does not need "who are all the members", which is SWIM's whole
job. It needs "which good peers should I talk to right now, in a network where
some peers lie", which is a different problem with a different solution.

## So what did this project actually demonstrate?

The Cardano monitor did not run SWIM against Cardano nodes; it ran SWIM's
*failure-detection state machine*, fed by direct TCP observations, over a real
Cardano cluster. That distinction is the lesson. The transferable skills are the
concepts, not the packet format:

- **Failure detection**: distinguishing down from slow, and the accuracy-versus-
  speed dial, which every monitoring and health-check system faces.
- **Weak consistency and convergence**: being comfortable with nodes that
  disagree briefly and agree eventually, the mental model behind gossip,
  anti-entropy, and eventually-consistent stores.
- **Gossip and dissemination**: spreading information without a central
  coordinator, which is exactly the shape of blockchain transaction and block
  propagation.
- **Partitions and observability**: understanding why a partition looks like mass
  death, and why a monitor's vantage point matters.

Those are the ideas an infrastructure engineer working on Cardano relays, health
checks, or network observability reaches for constantly, even though the specific
protocol underneath is Ouroboros and not SWIM.

## Further reading

- Das, Gupta, Motivala, *SWIM: Scalable Weakly-consistent Infection-style Process
  Group Membership Protocol* (2002), the original paper.
- HashiCorp's `memberlist` and Serf, the best-known production SWIM
  implementations, with the "Lifeguard" refinements that further reduce false
  positives.
- The Cardano networking design documentation on peer-to-peer governance and the
  Ouroboros network layer.

## Commit and tag

```bash
git add .
git commit -m "docs(ch11): design, tradeoffs, and why Cardano does not use SWIM"
git tag ch11
```

Next up: [Chapter 12 - Publish](../12-publish/), the last step: make sure CI is
green on every supported Python, the coverage gate holds, and cut the first
release.
