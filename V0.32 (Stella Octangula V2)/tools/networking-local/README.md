# Local multiplayer experiment (historical)

For V0.32, use the [integrated game and server scripts](../examples/multiplayer/) or the [standalone room host](../networking/HOSTING.md). The design proposals and limits below describe the original loopback experiment.

This is a **standalone proof of concept**, not a built-in TRE networking API or a
production multiplayer system. It uses only the Python standard library and
does not require the TRE extension or an Internet connection.

## Try it

From this directory:

```sh
python loopback.py
python -m unittest -v test_loopback
```

The first command starts a server on an ephemeral TCP port bound **only** to
`127.0.0.1`, connects two local clients, issues one input from each, verifies
both see the same snapshot, disconnects one client, prints the remaining
player, and closes all sockets. No configuration, server account, external
backend, or open public port is needed.

Example use from another local Python script:

```python
import asyncio
from loopback import LoopbackServer, LoopbackClient

async def main():
    server = LoopbackServer()
    client = None
    try:
        port = await server.start()  # 0 means ephemeral local port
        client = await LoopbackClient.connect(port)
        print(await client.state())
        await client.move(1, 0)
        print(await client.state())
    finally:
        if client is not None:
            await client.close()
        await server.close()

asyncio.run(main())
```

## Protocol and trust model

Each message is one UTF-8 JSON object followed by a newline. No pickle,
executable deserialization, object construction from untrusted data, file
transfer or commands are supported. The server allocates a player ID and
owns its integer X/Z grid position. Clients may request only one cardinal
step (or a no-op) at a time; they cannot submit a position, another player's
ID, a diagonal step, or a replayed/out-of-order sequence. The authoritative
server clamps positions to [-16, 16] and publishes full, sorted, revisioned
snapshots after joining, accepted input or disconnect, to every live peer.
A client can use each snapshot to update its own visual instances in TRE.
This sample deliberately does not run client-side physics prediction.

Example input:

```json
{"type":"input","seq":1,"dx":1,"dz":0}
```

Example state:

```json
{"type":"state","revision":4,"players":[{"id":1,"x":1,"z":0,"seq":1},{"id":2,"x":0,"z":-1,"seq":1}]}
```

Bounds and safeguards:

- 8 admitted concurrent players; listener binds the literal IPv4 loopback
  address, never a wildcard or LAN/Internet address.
- 512 bytes maximum per client message including newline; strict UTF-8,
  duplicate-key and non-finite JSON rejection, type and field validation.
- 20 accepted input steps per sliding second per player, not a fixed-step
  simulation. Input sequence must increase exactly by one.
- 4 KiB server message size limit, 16 KiB application/transport pending
  output limit before closing a slow peer. OS-managed TCP buffer sizes vary.
- 15 seconds without a complete input disconnects a player; no-op can
  serve as a local heartbeat. Invalid/flooded packets disconnect immediately.
- Server-side mutation and snapshot publication occur serially in one event
  loop. Shutdown closes accepted clients and the listener.

These are **prototype safeguards**, not a full security boundary. Local
processes are not authenticated; malicious software on the same host can
connect, and the listener/backlog is not a hardened connection-rate guard.
TCP has head-of-line blocking and no latency prediction. The sample has no
account identity, encryption, reconnect/session resumption, collision
prediction, input smoothing, anti-cheat beyond input validation, or
large-world synchronization. It is intentionally not exposed to other
machines.

## Next-stage API proposal (not implemented)

After design review, keep networking separate from TRE's render loop. A
possible thin Python interface might be:

```python
# Proposed names only; these do not exist in TRE V0.30.
session = tre.net.connectLocal(port)
session.sendInput({"move": (1, 0)})
for snapshot in session.poll():   # nonblocking, main-thread application
    update_models(snapshot)
session.close()
```

A later LAN/Internet implementation would first need authenticated player
identity, encrypted transport (TLS or reviewed datagram protocol), strict
protocol version negotiation, handshake and connection caps, disconnect
and rejoin policy, denial-of-service limits, server-side simulation tick
and input budgets, reconciliation/interpolation, and reproducible latency
and packet-loss testing. The renderer should receive immutable snapshots on
its own thread; network handlers must never call GPU APIs. Design and audit
the trust model before allowing any non-loopback bind or exposing a port.

## Verification

The included tests create real loopback TCP sockets for two-client state
sync, cardinal movement and world clamping, malformed/oversized packets,
duplicate JSON keys, forged position claims, rate cap, 8-peer cap, idle
timeout, disconnect/rejoin, and active-client shutdown. A focused unit test
covers the pending-output guard without depending on nondeterministic OS TCP
buffer sizes. Tested locally with CPython 3.12 and 3.13; no remote server,
Internet, or LAN testing has been performed.
