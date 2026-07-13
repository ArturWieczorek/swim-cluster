# Chapter 06 - The UDP transport and wire format

> Goal: leave the test bench and get on the network. Define exactly how a message
> becomes bytes, turn those bytes back into a message, and send them over a real
> UDP socket. The pure core we built does not change at all; we just give it a
> real way to talk.

## Two jobs, kept separate

Getting a message from one machine to another is two distinct problems, and we
solve them in two files:

- **What the bytes are** (`wire.py`): the exact layout of a message on the wire.
  This is pure and fully testable, so it stays under the 100 percent coverage
  gate.
- **How the bytes move** (`udp.py`): opening a socket and calling `sendto` and
  `recvfrom`. This touches the operating system and the network, so it cannot be
  unit tested deterministically. We keep it as thin as possible and cover it with
  an integration test instead.

Keeping these apart is why the socket code is only a couple of dozen lines: all
the fiddly detail is in `wire.py`, where tests can pin it down exactly.

## The wire format

A protocol is an agreement about bytes. Both ends must lay out and read a message
identically, down to the order of the bytes in a number. Ours:

```
   byte 0        : message type   (1 = Ping, 2 = Ack, 3 = PingReq)
   bytes 1..4    : seq            (unsigned 32-bit, big-endian)
   then          : source address
   (PingReq only): target address
   then          : gossip: a 1-byte count, then that many members

   an address is:  2-byte host length, host (UTF-8), 2-byte port
   a member is  :  1-byte state code, 4-byte incarnation, then an address
```

Two details worth calling out:

- **Big-endian, always.** The `!` in every `struct` format means network byte
  order. Machines disagree on how to store multi-byte numbers internally; picking
  one order for the wire means both ends read the same bytes the same way.
- **Length-prefixing.** A host name is a variable-length string, so we write its
  length first. The reader knows exactly how many bytes to consume before the
  next field begins. The gossip list uses the same idea with a count.

`encode` walks a message and produces bytes. `decode` uses a small `_Reader`
cursor that reads one field at a time and, crucially, **fails loudly** on
anything wrong: an unknown type, a truncated packet, a bad state code, or extra
trailing bytes. A parser that guesses is a security bug waiting to happen; ours
raises `ValueError`.

## The round trip

The property that matters for any serializer is the **round trip**: for every
message `m`, `decode(encode(m)) == m`. If that holds for all message shapes and
all field values, encoding and decoding genuinely agree. The tests check it for
every message type, with and without gossip, for every member state, and even for
a sequence number near the 32-bit ceiling.

## UDP, and why it fits

`udp.py` binds a socket and offers `send`, `receive`, and `close`. The address it
binds is what the node advertises as itself, so replies know where to go.

UDP is connectionless and can silently drop packets. For most protocols that is a
headache; for SWIM it is a perfect match, because the protocol already treats a
missing reply as normal. A dropped ping is just an unanswered probe, and chapters
02 to 04 built the entire suspicion machinery precisely to handle that. There is
no connection to establish, so a node can probe any peer at any instant, which is
exactly the freedom the failure detector wants.

## Test first (red)

`tests/test_wire.py` (unit) covers the round trip and the rejection of garbage.
`tests/test_udp.py` (integration) binds two real sockets on the loopback
interface and sends messages between them, including a reply addressed back to a
message's source, and a receive that times out when nothing arrives.

```bash
pytest tests/test_wire.py            # fast, pure
make test-integration                # opens real sockets
```

## Make it pass (green)

`wire.py` and `udp.py` are new. `pyproject.toml` gains a `[tool.coverage.run]`
section that omits `udp.py` from the gate, with a comment saying why.

```bash
make check                 # unit tests, gate at 100 percent
make test-integration      # the socket tests
```

Green on both. Our messages now travel over a real network, and we proved the
bytes survive the trip.

## What we set up in this chapter

- `src/swimcluster/wire.py`: `encode`, `decode`, and the `_Reader` cursor.
- `src/swimcluster/udp.py`: `UdpTransport` (bound socket, send/receive/close).
- `pyproject.toml`: coverage omit for the socket module.
- `tests/test_wire.py` (unit), `tests/test_udp.py` (integration).

## Glossary

- **Wire format / serialization**: the exact byte layout of a message.
- **Big-endian / network byte order**: the agreed order for multi-byte numbers
  on the wire.
- **Length-prefixing**: writing a field's length before the field so the reader
  knows where it ends.
- **Round trip**: `decode(encode(m)) == m`; the test that a serializer is sound.
- **UDP datagram**: a single, self-contained, possibly-lost packet.

## Commit and tag

```bash
git add .
git commit -m "feat(ch06): a binary wire format and a real UDP transport"
git tag ch06
```

Next up: [Chapter 07 - The agent runtime](../07-the-agent-runtime/), where we put
the pieces together into a node that actually runs: it binds a socket, joins via
a seed peer, and drives the detector on a background thread.
