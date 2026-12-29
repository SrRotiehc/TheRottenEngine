"""One-port matchmaking and local administration for the TRE transport."""
from __future__ import annotations

import argparse
import threading
import time

from tre_net import Client, Server, ProtocolError, MAX_PEERS, MAX_SEQUENCE, _int


def _label(value):
    if (type(value) is not str or not 1 <= len(value) <= 32 or not value.isascii()
            or any(not (c.isalnum() or c in "_-") for c in value)):
        raise ValueError("mode and region need 1..32 ASCII letters, digits, - or _")
    return value


def _match(mode, region, skill, room):
    if not _int(skill, 0, 10000) or (room is not None and not _int(room, 1, MAX_SEQUENCE)):
        raise ValueError("invalid skill or room")
    return dict(mode=_label(mode), region=_label(region), skill=skill, room=room)


def find_match(port, *, mode="default", region="local", skill=0, room=None, **connection):
    """Connect to the closest compatible lobby or a specific existing room."""
    return Client.connect(port, match=_match(mode, region, skill, room), **connection)


class MatchHost(Server):
    """Each room is an isolated Server simulation. One TCP/TLS endpoint owns all sockets."""
    def __init__(self, factory=None, *, modes=("default",), regions=("local",),
                 players=4, max_rooms=8, max_clients=32, skill_gap=250, empty_timeout=15,
                 tick_rate=30, send_rate=None, idle_timeout=15, deltas=True, compression=True):
        super().__init__(tick_rate=tick_rate, send_rate=send_rate, max_clients=max_clients,
                         idle_timeout=idle_timeout, deltas=deltas, compression=compression)
        if factory is not None and not callable(factory):
            raise TypeError("factory must be callable")
        if not _int(players, 1, max_clients) or not _int(max_rooms, 1, MAX_PEERS):
            raise ValueError("invalid room capacity or count")
        if not _int(skill_gap, 0, 10000) or not _int(empty_timeout, 0, 3600):
            raise ValueError("invalid matchmaking gap or empty timeout")
        if isinstance(modes, str) or isinstance(regions, str):
            raise TypeError("pass a sequence of mode or region labels")
        self.modes = frozenset(map(_label, modes))
        self.regions = frozenset(map(_label, regions))
        if not self.modes or not self.regions:
            raise ValueError("at least one mode and region are required")
        self.players, self.max_rooms, self.skill_gap = players, max_rooms, skill_gap
        self.empty_timeout, self.factory = empty_timeout, factory
        self._rooms = {}
        self._rooms_lock = threading.Lock()
        self._next_room = 1

    def _request(self, hello):
        data = hello.pop("match", None)
        if type(data) is not dict or set(data) != {"mode", "region", "skill", "room"}:
            raise ProtocolError("expected a matchmaking request")
        request = _match(**data)
        if request["mode"] not in self.modes or request["region"] not in self.regions:
            raise ProtocolError("unknown game mode or region")
        return request

    def rooms(self):
        with self._rooms_lock:
            games = tuple(self._rooms.values())
        return [dict(game.status(), room=game.room_id, mode=game.mode, region=game.region,
                     skill=game.skill) for game in games]

    def room(self, room_id):
        """Local operator access to the room and its game snapshot."""
        if not _int(room_id, 1, MAX_SEQUENCE):
            raise ValueError("invalid room")
        with self._rooms_lock:
            return self._rooms[room_id]

    def snapshot(self):
        return {"tick": self._tick, "rooms": self.rooms()}

    def close_room(self, room_id):
        game = self.room(room_id)
        game.set_accepting(False)
        game._stop.set()
        with game._lock:
            for peer in game._peers.values():
                peer.reason = "room_closed"
                peer.stop.set()

    def _select(self, request):
        mode, region, skill = request["mode"], request["region"], request["skill"]
        with self._rooms_lock:
            games = tuple(self._rooms.values())
        choices = []
        for game in games:
            if request["room"] is not None and request["room"] != game.room_id:
                continue
            gap = abs(game.skill - skill)
            if (game.running and game._accepting and game.mode == mode and game.region == region
                    and gap <= self.skill_gap and len(game._peers) < self.players):
                choices.append((gap, -len(game._peers), game.room_id, game))
        if choices:
            return min(choices)[-1]
        if request["room"] is not None or len(games) >= self.max_rooms or self._next_room > MAX_SEQUENCE:
            return None
        rid = self._next_room
        self._next_room += 1
        options = self.factory(rid, mode, region) if self.factory else {}
        if type(options) is not dict or set(options) - {"initial_state", "on_input", "on_inputs",
                                                       "on_join", "on_leave", "on_tick"}:
            raise ValueError("invalid game factory result")
        game = Server(**options, max_clients=self.players, tick_rate=self.tick_rate,
                      idle_timeout=self.idle_timeout, send_rate=self.send_rate,
                      deltas=self.deltas, compression=self.compression)
        game._host = self
        game.room_id, game.mode, game.region, game.skill = rid, mode, region, skill
        game.port, game.host, game.empty_since = self.port, self.host, None
        with self._rooms_lock:
            self._rooms[rid] = game
        self._events.add({"type":"room_open", "room":rid, "mode":mode, "region":region})
        return game

    def _step(self, dt):
        self._tick += 1
        with self._lock:
            peers = tuple(self._peers.values())
        for peer in peers:
            if peer.done.is_set():
                with self._lock:
                    self._peers.pop(peer.id, None)
                continue
            if peer.room_id is not None or not peer.ready.is_set() or peer.stop.is_set():
                continue
            try:
                game = self._select(peer.request) if self._accepting else None
            except Exception as error:
                self._events.add({"type":"factory_error", "error":type(error).__name__})
                game = None
            if game is not None:
                with game._lock:
                    if game.running and game._accepting:
                        game._peers[peer.id] = peer
                        peer.room_id = game.room_id
                        continue
            peer.reason = "match_unavailable"
            peer.stop.set()
            self._events.add({"type":"match_rejected", "id":peer.id})
        with self._rooms_lock:
            games = tuple(self._rooms.values())
        for game in games:
            if game.running:
                start = time.perf_counter()
                try:
                    game._step(dt)
                except Exception as error:
                    game._events.add({"type":"server_error","error":type(error).__name__})
                    game._stop.set()
                game.network_ms = (time.perf_counter() - start) * 1000
            for event in game.poll():
                self._events.add(dict(event, room=game.room_id))
            if game._peers:
                game.empty_since = None
            elif game.empty_since is None:
                game.empty_since = time.monotonic()
            if (not game.running or (game.empty_since is not None and
                                     time.monotonic() - game.empty_since >= self.empty_timeout)):
                self.close_room(game.room_id)
                with self._rooms_lock:
                    self._rooms.pop(game.room_id, None)
                self._events.add({"type":"room_closed", "room":game.room_id})

    def close(self):
        super().close()
        with self._rooms_lock:
            for game in self._rooms.values():
                game._stop.set()
                with game._lock:
                    game._peers.clear()
            self._rooms.clear()


def command(host, line):
    """Commands from the local terminal only. Never called on network data."""
    parts = line.split()
    if not parts:
        return ""
    op, *args = parts
    if op == "status" and not args:
        return host.status()
    if op == "rooms" and not args:
        return host.rooms()
    if op == "kick" and len(args)==1:
        return host.kick(int(args[0]))
    if op == "close" and len(args)==1:
        host.close_room(int(args[0]))
        return "closing"
    if op in ("lock","unlock","pause","resume") and len(args)<=1:
        target = host.room(int(args[0])) if args else host
        if op in ("lock","unlock"):
            target.set_accepting(op=="unlock")
        else:
            target.pause(op=="pause")
        return target.status()
    if op=="quit" and not args:
        host.close()
        return "stopped"
    raise ValueError("status | rooms | kick PLAYER | close ROOM | lock/unlock/pause/resume [ROOM] | quit")


def main():
    parser = argparse.ArgumentParser(description="Host TRE rooms. Loopback by default.")
    parser.add_argument("--console", action="store_true", help="Read administration commands from this terminal")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--players", type=int, default=4)
    parser.add_argument("--rooms", type=int, default=8)
    parser.add_argument("--mode", action="append")
    parser.add_argument("--region", action="append")
    parser.add_argument("--allow-remote", action="store_true")
    parser.add_argument("--cert")
    parser.add_argument("--key")
    parser.add_argument("--client-ca")
    args = parser.parse_args()
    tls = None
    if args.allow_remote or any((args.cert,args.key,args.client_ca)):
        if not all((args.cert,args.key,args.client_ca)):
            parser.error("provide --cert, --key and --client-ca together")
        from tre_net import server_tls
        tls = server_tls(args.cert, args.key, args.client_ca)
    with MatchHost(players=args.players, max_rooms=args.rooms, modes=args.mode or ("default",),
                   regions=args.region or ("local",)) as host:
        port = host.start(args.port, host=args.host, tls=tls, allow_remote=args.allow_remote)
        print("TRE match host", host.host, port, flush=True)
        try:
            while host.running:
                if args.console:
                    try:
                        print(command(host, input("tre> ")), flush=True)
                    except (ValueError, KeyError) as error:
                        print("Invalid command or room", error, flush=True)
                    except EOFError:
                        break
                    continue
                for event in host.poll():
                    print(event["type"], event.get("room","-"), event.get("id","-"), flush=True)
                time.sleep(.2)
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
