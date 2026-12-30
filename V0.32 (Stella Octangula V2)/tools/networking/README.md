# TRE V0.32 · Multiplayer networking

The V0.32 desktop module embeds this transport. Use [startServer and connect](../../docs/STELLA_3D_REDE.pt-BR.md) or run the [two-script game](../examples/multiplayer/). The standalone workflow below is still supported.

**[Host rooms, match players and synchronize physics](HOSTING.md)** · [Dedicated server](tre_host.py) · [Two-process demo](physics_demo.py)

Run `python tre_host.py --console` to host locally. For matchmaking, ship `tre_host.py` beside `tre_net.py`. Add `tre_physics.py` when a game uses physics replication. The original single-server examples below only need `tre_net.py`.

`tre_net.py` is an official **optional, standalone Python module** for small
real-time games, using Python 3.11+ standard-library TCP sockets and optional
mutually authenticated TLS. It can run independently of the renderer and physics.
It uses the Python standard library.
It creates no socket, worker or listener merely on import.

Copy `tools/networking/tre_net.py` next to your game's `main.py` (or add this
folder to your Python module search path). Then `from tre_net import Server,
Client` works even when `tre` is not installed on a dedicated server. Keep the
network module with all the other `.py` assets when exporting your game.

## Try two real clients

Run these commands from `V0.32 (Stella Octangula V2)/tools/networking`.

```sh
python3 grid_demo.py
python3 -m unittest -v test_network test_host
```

The demo starts an ephemeral localhost TCP server, connects two independent
clients, sends one input from each, and checks that both receive the same
server-owned positions. It closes every connection on completion. No TRE
extension, Internet, account or server configuration is needed.

To try two graphical TRE clients in separate terminals, with `tre` installed:

```sh
python3 grid_demo.py --server --port 8765
# Terminal 2 (and again in terminal 3):
python3 tre_client.py --port 8765
```

Use W/A/S/D key taps to move a cube. Both windows see authoritative positions
from the same server. The client updates TRE models only from its main/render
thread; the network workers publish timing only and never touch graphics. No client sends its own
position or other players' position. The grid is deliberately small and
illustrative, not an automatic networked physics engine.

## Lowering simulation and transport costs

The original options still send one complete snapshot per simulation tick. Opt into the features below independently. Keep the original connection settings for peers running an older server.

```python
from tre_net import Server, Client

def apply_moves(state, commands):
    for player, sequence, message in commands:
        step = message.get("step")
        if type(step) is int and -1 <= step <= 1:
            pos = state["positions"].setdefault(str(player), [0, 0])
            pos[0] += step
    return state

server = Server({"positions": {}}, tick_rate=60, send_rate=20,
                on_inputs=apply_moves, deltas=True, compression=True)
port = server.start()
try:
    with Client.connect(port, deltas=True, compression=True,
                        interpolation="positions") as client:
        client.send_input({"step": 1})
        # Inside the render loop, process client.poll() and draw client.sample().
finally:
    server.close()
```

- `on_inputs(state, commands)` receives one ordered list of `(player_id, sequence, payload)` triples per nonempty tick. It replaces `on_input`. Each batch gets a private working copy. Validate every move before applying it. Returning a replacement commits the batch. Raising `RejectInput` rejects the batch as a unit. Acknowledgements report processed inputs.
- `send_rate` ranges from 1 through `tick_rate`. New clients get an immediate full snapshot. Simulation and the locally readable server snapshot continue every tick.
- A client requesting `deltas=True` can receive smaller patches over ordered TCP. A patch contains a base tick, changed paths, the new tick, membership and acknowledgements. Full states are sent on joins, at least every two seconds and whenever a patch would be larger or exceed limits. `poll()` continues to return complete snapshots.
- `compression=True` enables zlib level 1 on snapshots of at least 256 bytes when this saves space. Compressed and decompressed messages must both fit the original limits. Both ends have to opt in to each encoding. Clients with default settings keep the original wire format.
- Set `interpolation` to a state field containing a dictionary of player IDs mapped to two or three numeric coordinates. Call `client.sample()` each render frame for interpolated remote positions, delayed by one received interval. The local player receives the newest position. New, removed and nonnumeric entries follow the latest snapshot.
- `server.network_ms` measures the latest simulation tick including callbacks and snapshot preparation. `client.network_ms` measures received snapshot processing. Neither measures round-trip latency. When TRE is imported, `renderStats()["networkMs"]` reads the most recent sample in this process. Use the individual objects to distinguish multiple clients or servers. The counters `sent_snapshots`, `delta_snapshots` and `compressed_snapshots` count packets queued for peers.

## API

```python
from tre_net import Server, Client, RejectInput

# All callbacks run on the server's single simulation thread. Only local
# trusted application code can decide what input means.
def join(state, player_id):
    state["players"][str(player_id)] = 0
    return state

def move(state, player_id, payload):
    if set(payload) != {"step"} or type(payload["step"]) is not int or abs(payload["step"]) > 1:
        raise RejectInput()
    state["players"][str(player_id)] += payload["step"]
    return state

def leave(state, player_id):
    state["players"].pop(str(player_id), None)
    return state

# Dedicated server process (the example grid_demo.py --server handles loop).
server = Server({"players": {}}, on_join=join, on_input=move, on_leave=leave)
port = server.start(8765)  # defaults to 127.0.0.1; port=0 chooses ephemeral port
# server.poll() -> join/leave/input_rejected/callback_error/stopped events
# server.snapshot() -> private copy of latest authoritative snapshot
# server.close() -> closes listener and all peer worker threads
```

```python
# Separate client process:
from tre_net import Client
client = Client.connect(8765)  # bounded connect/handshake, outside render loop
try:
    sequence = client.send_input({"step": 1})  # queues locally, does not wait for server
    # In your ordinary TRE loop:
    for event in client.poll():
        if event["type"] == "state":
            update_game_models(event["state"])  # your render-thread function
finally:
    client.close()
```

| Interface | Meaning |
|---|---|
| `Server(initial_state=None, *, on_input=None, on_join=None, on_leave=None, on_tick=None, tick_rate=20, max_clients=8, idle_timeout=15.0)` | Server-owned JSON state; callbacks optional; tick 1–60 Hz, 1–32 reserved/admitted peers, idle timeout 1–120 s. |
| `server.start(port=0, *, host="127.0.0.1", tls=None, allow_remote=False)` | Open listener explicitly, return bound port. One start per object. |
| `server.running`, `server.port`, `server.host` | Listener lifecycle and chosen endpoint. |
| `server.poll()`, `server.snapshot()`, `server.close()` | Drain local events, copy latest authoritative state, close resources. |
| `Client.connect(port, *, host="127.0.0.1", tls=None, server_hostname=None, allow_remote=False)` | Connect with timeouts; version negotiation, optional mutual TLS. |
| `client.id`, `client.connected` | Connection-scoped server-assigned identifier and observed connection state. |
| `client.send_input(payload)` | Nonblocking queue of bounded JSON **object**, returning monotonic sequence number; `BufferError` if client queue full. |
| `client.poll()` | Drain events; only latest unconsumed snapshot is retained. `connected`, `state`, `disconnected` (reason) and `overflow` if events discarded. |
| `client.close()` | Close and join network worker; idempotent. Context manager closes automatically. |
| `client.reconnect()` | Close old connection and return a new `Client` with same connection options; fresh server ID, not session/account resumption. Call outside render loop. |
| `server_tls(certfile,keyfile,cafile)`, `client_tls(certfile,keyfile,cafile)` | Strict TLS >=1.2 contexts requiring X.509 strict certificate verification; local user-provided files. |

The server invokes `on_join(state,id)`, `on_input(state,id,payload)`,
`on_leave(state,id)`, and `on_tick(state,dt)` (dt = 1/tick_rate seconds). Each
gets a private copy of state; return a JSON dict as replacement or `None`
to keep the prior state. Raise `RejectInput` to refuse user input, rather
than updating it. Processing acknowledgements include rejected inputs: they
mean *processed*, not proof of mutation. Server callback exceptions record
only the error class/name in server events; prior state remains unchanged.
Failed join rejects the peer; failed tick stops the server. Callbacks must be
fast, nonblocking and not call the server's own blocking shutdown from its
tick thread. External side effects in callbacks cannot be rolled back.

Snapshot example (state data is game-defined, the rest is protocol-defined):

```json
{"type":"state","tick":42,"players":[1,2],"acks":{"1":3,"2":1},"state":{"positions":{"1":[2,0],"2":[0,-1]}}}
```

`tick` increases monotonically for one connection, `players` lists admitted
connection IDs, `acks` maps each to last processed input sequence. Every tick
publishes a bounded snapshot by default. Delta compression, interpolated
samples, matchmaking and host-authoritative physics are opt-in. The application
owns account persistence and prediction.
Do not put secret or player-private information in this shared state: every
admitted client receives the same snapshot. Use only server-local storage for
secrets. Network handlers never print payloads or keys.

## LAN / online with TLS (explicit opt-in)

The default is **literal loopback only**, no external listener. Plaintext
loopback trusts other processes on the same machine. Non-loopback binding or
connecting requires `allow_remote=True` **and** strict mutual TLS configured
with a server certificate/key and a trusted client CA; the client must have
its own certificate/key, a trusted server CA, and must verify the server's
certificate name. Never share private keys or include them in a game package.
Each player's certificate should be issued/provisioned privately by the game
operator. A certificate fingerprint appears in server-local join events, but
is not a persistent game account or permission system; the app decides access
and game authorization. Do not expose a server to the Internet without an
appropriate network perimeter, resource controls and operational review.

```python
# Example configuration shape only; replace with your own interface and certs.
from tre_net import Server, server_tls
context = server_tls("server.pem", "server.key", "trusted-clients-ca.pem")
server = Server({"players": {}})
# Choose an explicit local interface IP; never bind to a wildcard.
port = server.start(8765, host="192.168.1.10", tls=context, allow_remote=True)
```

```python
from tre_net import Client, client_tls
context = client_tls("player.pem", "player.key", "trusted-server-ca.pem")
client = Client.connect(8765, host="192.168.1.10", tls=context,
                        server_hostname="game.example.internal", allow_remote=True)
```

Host must be a literal IPv4/IPv6 unicast address, not a DNS name or wildcard;
`server_hostname` is the expected certificate SAN name, **not** another
socket destination. If omitted the certificate must match the chosen IP.
Certificate files must already exist, use standards-compliant CA key usage and leaf extensions, and be trusted by the game operator;
the standalone server does not fetch identities or request a port mapping. The integrated desktop server supports explicit `nat=True` via NAT-PMP. Mutual TLS
was tested on real loopback sockets with a disposable local CA, not on an
Internet or LAN deployment. Do not weaken certificate verification to make a
connection work. Unverified clients, wrong certificate names/CA and plaintext
connections to TLS server are rejected.

## Protocol and limits

- TCP length-prefixed UTF-8 JSON objects, 4-byte unsigned big-endian payload
  length; protocol version 1 handshake. Inbound 2 KiB payload, outbound 16 KiB,
  shared state <=12 KiB (complexity/depth also bounded, with snapshot overhead
  reserved). No pickle, executable serialization, remote commands, file
  transfer or code execution. Input keys and semantics are validated by local
  callbacks, not guessed by the networking module.
- Numeric ranges and finite values only, strict UTF-8, duplicate JSON keys
  rejected, nested object/array depth/node limits and exact sequence checks;
  malformed/protocol-violating peers disconnect. No client can set server state
  directly. Server assigns IDs; reconnect gets a new ID.
- Up to 32 reserved peer slots, including pending TLS/hello handshakes, before
  worker creation; default 8. Up to 64 admitted connection attempts per second
  when capacity permits; excess sockets close. TLS/hello stage timeout 3 s,
  complete-message idle timeout, client automatic heartbeat and server snapshot
  timeout. TCP buffers and OS backlog remain OS-managed. No general DDoS
  guarantee; untrusted public traffic should be handled by a perimeter.
- Per peer inbox 32 messages, max 8 commands per peer per tick, 30 input and
  60 total messages per sliding second; overload disconnects. Four pending
  outbound frames per peer; slow receiver disconnects rather than piling up
  snapshots. Client-side input queue 32 frames, queue-full reports error before
  sequence increment. Coalesced snapshots, events bounded at 128 with explicit
  overflow report. Worker sockets have bounded IO timeouts and shutdown closes
  all reserved/admitted peers. One IO thread per connection handles its socket
  (including TLS), never concurrent SSL read/write from different threads.
- Server state mutation is serialized by one fixed-tick thread; if it falls
  behind, it does not try to replay an unbounded backlog of missed ticks.
  Local callback complexity is the application's responsibility. This is a
  modest reliable TCP transport, not a hardened MMO/competitive shooter stack.
  TCP can delay later messages behind an earlier one. The transport does not supply UDP, accounts, reconnect state resumption, browser transport or managed hosting.

## Validation

Run `python3 -m unittest -v test_network test_host` (requires local `openssl` command for
TLS certificate fixture; no external network). Tests cover two simultaneous
clients, authoritative state and per-client sequence acknowledgements,
application-level invalid-input rollback, fresh reconnect IDs, automatic
heartbeat, clean shutdown and idle/partial-handshake cleanup, malformed
framing/UTF-8/JSON, version/sequence validation, input rate/capacity and
pending queue/event bounds, remote policy guard, and mutual TLS with two
clients plus wrong hostname, wrong CA, missing client cert and plaintext
rejection. All sockets in tests use loopback. Keys are disposable temp files,
not included in the repository or deliverables.

Optional actual TRE graphical smoke test (the engine must be installed and
SDL/GL context working):

```sh
python3 test_tre_integration.py
# Linux software/offscreen example if those drivers are installed:
SDL_VIDEODRIVER=offscreen LIBGL_ALWAYS_SOFTWARE=1 python3 test_tre_integration.py
```

It starts a real server, connects an independent mover and launches the
actual `tre_client.py --smoke` entry point in a second process. The TRE client
consumes two player instances received over TCP, renders them and captures
non-background red pixels; it exits rather than leaving a window or server
running. Verified locally with the V0.30 packaged Linux abi3 extension,
CPython 3.12, SDL offscreen/llvmpipe: `TRE_NETWORK_RENDER_OK 128 96 2 8`.
The transport tests do not require TRE. Physical GPU, non-loopback network,
Windows/mobile/Web runtime and sustained large-scale performance were not
validated by this local proof.

The separate `.github/workflows/v030-network.yml` exercises the pure Python
transport on Linux and Windows across Python 3.11–3.15, verifies runner-provided
OpenSSL explicitly, and runs the actual TRE integration against the packaged
Linux abi3 extension under Xvfb/llvmpipe. It also tests matchmaking and automatic TRE physics replication. No external service or server is
contacted by the network tests. The dedicated workflow leaves existing engine
build/package workflows and API counts unchanged.
