# Hosting, matchmaking and automatic physics

[Transport reference](README.md) · [Two-process example](physics_demo.py) · [Português](../../docs/GUIA.pt-BR.md#ray-tracing-e-multiplayer)

For a single game and server pair in V0.32, start with the [integrated example](../examples/multiplayer/) and the [mutual TLS and NAT-PMP guide](../../docs/STELLA_3D_REDE.pt-BR.md). The steps below cover the standalone room host, matchmaking and physics replication.

Copy `tre_net.py`, `tre_host.py` and `tre_physics.py` together. The server and matchmaking code use only Python 3.11+ standard library modules. The physics demo and automatic timer integration need the native engine. Nothing starts listening on import.

## Run a server

From this directory, run `python tre_host.py --port 8765 --rooms 4 --players 4 --mode arena --region br --console`. This hosts an empty game on loopback. The first compatible player creates a room. Run this in another process to join.

```python
from tre_host import find_match

with find_match(8765, mode="arena", region="br", skill=1250) as player:
    print(player.id, player.room_id)
    input("Press Enter to leave")
```

`--console` accepts commands only from the host's terminal. Omit it for a headless process with event logging. Use Ctrl+C to shut down. For a real game, supply the callbacks shown below. To play on a LAN, use a specific local interface address with `--host`, `--allow-remote`, `--cert`, `--key` and `--client-ca`. Clients pass `host`, `allow_remote=True`, `tls` and `server_hostname` to `find_match` just as for [mutual TLS](README.md#lan--online-with-tls-explicit-opt-in). Never put private keys in game downloads. This is self-hosting. This room host provides no managed service. For a single game with opt-in NAT-PMP, use the [integrated desktop server](../../docs/STELLA_3D_REDE.pt-BR.md).

| Terminal | Local Python API | Effect |
| --- | --- | --- |
| `status`, `rooms` | `host.status()`, `host.rooms()` | See player IDs, reserved slots, capacity, tick and transmission counters. Room rows include mode, region and seed rating. |
| `lock 1`, `unlock 1` | `host.room(1).set_accepting(False)` or `True` | Stop or resume admission to a room. Omit the room ID to control the entire host. |
| `pause 1`, `resume 1` | `host.room(1).pause(True)` or `False` | Suppress simulation callbacks and reject new commands while keeping the connection alive. Omit the ID for all rooms. Pause the local TRE world separately if needed. |
| `kick 3` | `host.kick(3)` | Disconnect that connection. A new connection gets a new ID. |
| `close 1` | `host.close_room(1)` | Stop the room at a tick boundary and disconnect its members. |
| `quit` | `host.close()` | Stop the listener and workers. |

A plain `Server` also implements `status`, `set_accepting`, `pause`, `kick` and context management. `Client.connect` without matchmaking retains its original handshake for plain servers.

## A game factory

```python
import time
from tre_host import MatchHost
from tre_net import RejectInput

def game(room_id, mode, region):
    def vote(state, player, message):
        if message != {"ready": True}:
            raise RejectInput()
        state["ready"][str(player)] = True
        return state

    def leave(state, player):
        state["ready"].pop(str(player), None)
        return state

    return dict(initial_state={"ready": {}}, on_input=vote, on_leave=leave)

with MatchHost(game, modes=("arena",), regions=("br",), players=4,
               max_rooms=6, skill_gap=150, tick_rate=30, send_rate=15) as host:
    print(host.start(8765), flush=True)
    while host.running:
        for event in host.poll():
            print(event)
        time.sleep(0.05)
```

Use the client above with `player.send_input({"ready": True})`. Read `player.poll()` on each frame. Each admitted client receives only its room's players, input acknowledgements and state. The host can read `host.room(id).snapshot()`. The factory runs on the simulation thread and returns options for a new `Server`. Valid keys are `initial_state`, `on_join`, `on_leave`, `on_input` or `on_inputs` and `on_tick`. Keep callbacks short. A slow callback delays all rooms on this listener. Never touch TRE model handles from those callbacks.

- `MatchHost` defaults to mode `default`, region `local`, four players per room, eight rooms, 32 total connections, a skill gap of 250 and 15 seconds before an empty room is retired. The cap of 32 includes pending handshakes.
- Mode and region are allowlisted labels, not measured latency. Skill is a player-supplied integer from 0 through 10,000. The host selects the closest seed rating within `skill_gap`, then the fullest room, then the lowest ID. Each new room uses the joining player's rating as its fixed seed. No account ranking is implied.
- `find_match(port, room=id, ...)` requires that specific compatible room. A full or unavailable destination refuses the connection. Handle `OSError`, `EOFError` and `ProtocolError` outside the render loop. `client.reconnect()` repeats the request with a fresh ID. Use a plain `Server` for a single game without matchmaking.

## Synchronize a ball

Run `physics_demo.py --host`, then `physics_demo.py` in a second terminal with the TRE module on `PYTHONPATH`. The host simulates a bouncing ball, Space adds an impulse and R resets it. Escape exits. The replica follows the authoritative movement. Both processes use one TCP endpoint.

```python
from tre_physics import PhysicsSync

# Host on the graphics thread. Use a plain Server or host.room(room_id).
publisher = PhysicsSync(server)
publisher.track("ball", simulated_ball)

# In the client process, bind a separate local model with the same name.
replica = PhysicsSync(client, interpolate=True, snap=10)
replica.track("ball", visible_ball)
```

Register once, then render and call `tre.flip()` normally. A timer captures the model state after native physics on the owner thread. The network tick sends the latest complete data, with optional deltas and compression. Clients receive position, rotation, linear velocity and angular velocity. A visual replica without a physics body receives position and rotation only. A replica with a writable body also receives both velocities. Disable local simulation for that world with `tre.setPhysicsAuto(False)` or `tre.setPhysicsAuto2D(False)` if the host owns all physics. Otherwise prefer visual replicas to prevent competing simulations.

- Host bindings require an active physics body. Use the same type on both ends. Model units are world coordinates, HUD units are pixels. Interpolation uses the previous two snapshots and shortest angular differences. A displacement of at least `snap` (100 by default) applies immediately. Use `interpolate=False` for direct updates.
- Use `automatic=False` and call `sync.update()` after each simulation step for manual clocks, paused views or custom lifecycle management. Automatic timers follow TRE simulation time and are canceled on scene changes. Close old bindings and register new ones when changing scenes or reconnecting.
- `track(name, body)` returns the bound object. `untrack(name)` removes the binding, leaving the replica at its last pose. Call `close()` before unloading objects, or use a context manager. Object creation and removal remain game decisions.
- One publisher per game, up to 48 named bodies per snapshot. Names use 1–64 UTF-8 bytes. The shared 12 KiB state limit includes `__tre_physics`, a reserved field. Values must be finite and within ±1 billion. If the combined frame exceeds the limit the host emits `physics_rejected` and sends game state without the physics field. Reduce the number of tracked bodies or the size of the game state.
- Native objects stay on the game thread. Network workers only exchange data. No client can upload a body transform through this binding. Validate game-specific commands before applying impulses or changes on the host.

<a id="adaptive-physics-playback-in-hana-v2"></a>

## Adaptive physics playback

Keep the host authoritative. For remote bodies, `PhysicsSync(client, adaptive=True, tick_rate=60)` uses the last twelve arrival stamps and server ticks. Pass the actual host tick rate. The default still interpolates the most recent pair. `sync.track("ball", model, reconcile=.35)` moves the local position 35% toward the target on each update, except for errors at or above `snap`. This setting is per update. Use `sync.stats()` to inspect the playback cursor, estimated jitter, delay, position error and snap count. A scene can own the sync binding with `tre.own(sync)` so its timer stops when leaving the scene.

Run `python benchmark_playback.py` for a deterministic jitter comparison. Adaptive playback trades additional delay for fewer jumps. See [measurements](../../docs/MEDICOES_V2.pt-BR.md).
