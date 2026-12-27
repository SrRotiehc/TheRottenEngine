"""Local-only authoritative grid networking experiment, not a TRE core API.

The server owns all positions. Clients send cardinal input steps, never
coordinates, authorities, class names or executable payloads.
"""
from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
import json
import time

HOST = "127.0.0.1"
MAX_CLIENTS = 8
MAX_INPUT = 512                     # bytes including newline
MAX_OUTPUT = 4096
MAX_PENDING_OUTPUT = 16 * 1024
MAX_INPUTS_PER_SECOND = 20
MAX_SEQUENCE = (1 << 31) - 1
WORLD_LIMIT = 16
IDLE_TIMEOUT = 15.0
CLOSE_TIMEOUT = 1.0


def reject_constant(value: str):
    raise ValueError("Non-finite JSON")


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def encode(value: dict) -> bytes:
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("utf-8") + b"\n"


def decode(line: bytes, limit: int) -> dict:
    if not line or not line.endswith(b"\n") or len(line) > limit:
        raise ValueError("Invalid message framing")
    value = json.loads(line.decode("utf-8", errors="strict"),
                       object_pairs_hook=unique_object,
                       parse_constant=reject_constant)
    if type(value) is not dict:
        raise ValueError("Message must be a JSON object")
    return value


def valid_int(x, lo, hi):
    return type(x) is int and lo <= x <= hi


async def read_message(reader: asyncio.StreamReader, limit: int, timeout: float):
    line = await asyncio.wait_for(reader.readline(), timeout)
    if not line:
        raise EOFError
    return decode(line, limit)


async def close_stream(writer: asyncio.StreamWriter):
    writer.close()
    try:
        await asyncio.wait_for(writer.wait_closed(), CLOSE_TIMEOUT)
    except (OSError, asyncio.TimeoutError):
        writer.transport.abort()


@dataclass
class Player:
    identifier: int
    writer: asyncio.StreamWriter
    x: int = 0
    z: int = 0
    sequence: int = 0
    times: deque = field(default_factory=deque)


class LoopbackServer:
    """All protocol mutations happen on one asyncio event loop.

    No app-level await occurs between validated input, mutation, revision
    increment and writing the resulting state to each live client.
    """

    def __init__(self, idle_timeout=IDLE_TIMEOUT):
        if not 0 < idle_timeout <= IDLE_TIMEOUT:
            raise ValueError("idle_timeout must be in (0, 15]")
        self.idle_timeout = idle_timeout
        self.server = None
        self.players: dict[int, Player] = {}
        self.next_id = 1
        self.revision = 0
        self.handlers: set[asyncio.Task] = set()
        self.closing = False

    async def start(self, port=0):
        if self.server is not None or self.closing:
            raise RuntimeError("Server already started or closed")
        if not valid_int(port, 0, 65535):
            raise ValueError("Invalid port")
        # Literal loopback only: no hostname resolution or wildcard binding.
        self.server = await asyncio.start_server(
            self._accept, HOST, port, limit=MAX_INPUT,
            backlog=MAX_CLIENTS,
        )
        return self.server.sockets[0].getsockname()[1]

    def _send(self, writer, message):
        data = encode(message)
        if len(data) > MAX_OUTPUT:
            raise RuntimeError("Internal oversized server packet")
        if writer.is_closing():
            return False
        if writer.transport.get_write_buffer_size() + len(data) > MAX_PENDING_OUTPUT:
            # Do not queue unbounded messages behind a stalled peer.
            writer.close()
            return False
        try:
            writer.write(data)
            return True
        except (OSError, RuntimeError):
            writer.close()
            return False

    def _state(self):
        return {
            "type": "state", "revision": self.revision,
            "players": [
                {"id": p.identifier, "x": p.x, "z": p.z, "seq": p.sequence}
                for _, p in sorted(self.players.items())
            ],
        }

    def _broadcast(self):
        self.revision += 1
        state = self._state()
        for player in tuple(self.players.values()):
            self._send(player.writer, state)

    def _apply(self, player: Player, msg: dict):
        if set(msg) != {"type", "seq", "dx", "dz"} or msg["type"] != "input":
            return "invalid_input"
        seq, dx, dz = msg["seq"], msg["dx"], msg["dz"]
        if (not valid_int(seq, 1, MAX_SEQUENCE) or seq != player.sequence + 1
                or not valid_int(dx, -1, 1) or not valid_int(dz, -1, 1)
                or abs(dx) + abs(dz) > 1):
            return "invalid_input"
        now = time.monotonic()
        while player.times and player.times[0] <= now - 1.0:
            player.times.popleft()
        if len(player.times) >= MAX_INPUTS_PER_SECOND:
            return "rate_limit"
        player.times.append(now)
        player.sequence = seq
        player.x = max(-WORLD_LIMIT, min(WORLD_LIMIT, player.x + dx))
        player.z = max(-WORLD_LIMIT, min(WORLD_LIMIT, player.z + dz))
        self._broadcast()
        return None

    async def _accept(self, reader, writer):
        task = asyncio.current_task()
        self.handlers.add(task)
        player = None
        try:
            if (self.closing or len(self.players) >= MAX_CLIENTS
                    or self.next_id > MAX_SEQUENCE):
                self._send(writer, {"type": "error", "code": "server_full"})
                return
            identifier = self.next_id
            self.next_id += 1
            player = Player(identifier, writer)
            self.players[identifier] = player
            self._send(writer, {"type": "welcome", "id": identifier})
            self._broadcast()
            while not self.closing and not writer.is_closing():
                try:
                    msg = await read_message(reader, MAX_INPUT, self.idle_timeout)
                except EOFError:
                    break
                except asyncio.TimeoutError:
                    self._send(writer, {"type": "error", "code": "idle_timeout"})
                    break
                except (ValueError, UnicodeError, RecursionError):
                    self._send(writer, {"type": "error", "code": "invalid_message"})
                    break
                error = self._apply(player, msg)
                if error:
                    self._send(writer, {"type": "error", "code": error})
                    break
        except (OSError, ConnectionError):
            pass
        finally:
            if player is not None:
                self.players.pop(player.identifier, None)
                if not self.closing:
                    self._broadcast()
            try:
                await close_stream(writer)
            finally:
                self.handlers.discard(task)

    async def close(self):
        self.closing = True
        if self.server is not None:
            self.server.close()
        # Let already-scheduled accept callbacks observe closing=True.
        # Python 3.12 wait_closed() also waits for accepted connections,
        # so close those before awaiting the listener.
        await asyncio.sleep(0)
        for p in tuple(self.players.values()):
            p.writer.close()
        # Each handler has a bounded close timeout; cancellation is a
        # fallback to avoid waiting for a stalled transport during shutdown.
        tasks = tuple(self.handlers)
        if tasks:
            done, pending = await asyncio.wait(tasks, timeout=2 * CLOSE_TIMEOUT)
            for task in pending:
                task.cancel()
            await asyncio.gather(*done, *pending, return_exceptions=True)
        self.players.clear()
        if self.server is not None:
            await asyncio.wait_for(self.server.wait_closed(), CLOSE_TIMEOUT)


class LoopbackClient:
    """Small example client; validates snapshots, does not predict positions."""

    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.identifier = None
        self.sequence = 0
        self.revision = -1

    @classmethod
    async def connect(cls, port):
        if not valid_int(port, 1, 65535):
            raise ValueError("Invalid port")
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(HOST, port, limit=MAX_OUTPUT),
            CLOSE_TIMEOUT)
        client = cls(reader, writer)
        try:
            hello = await read_message(reader, MAX_OUTPUT, CLOSE_TIMEOUT)
            if set(hello) != {"type", "id"} or hello["type"] != "welcome" or not valid_int(hello["id"], 1, MAX_SEQUENCE):
                raise ValueError("Server did not welcome client")
            client.identifier = hello["id"]
            return client
        except BaseException:
            await client.close()
            raise

    async def move(self, dx, dz):
        if (not valid_int(dx, -1, 1) or not valid_int(dz, -1, 1)
                or abs(dx) + abs(dz) > 1 or self.sequence >= MAX_SEQUENCE):
            raise ValueError("Expected a cardinal input step")
        self.sequence += 1
        self.writer.write(encode({"type": "input", "seq": self.sequence, "dx": dx, "dz": dz}))
        await asyncio.wait_for(self.writer.drain(), CLOSE_TIMEOUT)

    async def state(self):
        state = await read_message(self.reader, MAX_OUTPUT, CLOSE_TIMEOUT)
        if set(state) != {"type", "revision", "players"} or state["type"] != "state":
            raise ValueError("Expected state snapshot")
        if type(state["revision"]) is not int or state["revision"] <= self.revision:
            raise ValueError("Non-monotonic snapshot")
        players = state["players"]
        if type(players) is not list or len(players) > MAX_CLIENTS:
            raise ValueError("Invalid player list")
        ids = []
        for p in players:
            if (type(p) is not dict or set(p) != {"id", "x", "z", "seq"}
                    or not valid_int(p["id"], 1, MAX_SEQUENCE)
                    or not valid_int(p["x"], -WORLD_LIMIT, WORLD_LIMIT)
                    or not valid_int(p["z"], -WORLD_LIMIT, WORLD_LIMIT)
                    or not valid_int(p["seq"], 0, MAX_SEQUENCE)):
                raise ValueError("Invalid player state")
            ids.append(p["id"])
        if ids != sorted(set(ids)) or self.identifier not in ids:
            raise ValueError("Invalid player membership")
        self.revision = state["revision"]
        return state

    async def close(self):
        await close_stream(self.writer)


async def demo():
    server = LoopbackServer()
    clients = []
    try:
        port = await server.start()
        print(f"Local-only demo listening on {HOST}:{port}")
        a = await LoopbackClient.connect(port)
        clients.append(a)
        await a.state()
        b = await LoopbackClient.connect(port)
        clients.append(b)
        assert await a.state() == await b.state()
        await a.move(1, 0)
        assert await a.state() == await b.state()
        await b.move(0, -1)
        state = await a.state()
        assert state == await b.state()
        print(json.dumps(state, indent=2))
        await b.close()
        remaining = await a.state()
        print("After client 2 disconnect:", remaining)
    finally:
        for client in clients:
            await client.close()
        await server.close()


if __name__ == "__main__":
    asyncio.run(demo())
