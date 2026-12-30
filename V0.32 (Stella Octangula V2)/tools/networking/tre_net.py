"""Opt-in TRE game networking, independent from renderer and CPython extension.

Only bounded data messages; server owns game state. Standard-library TCP and
optional mutually authenticated TLS. Nothing listens until Server.start().
"""
from __future__ import annotations

from collections import deque
import copy
from dataclasses import dataclass, field
import hashlib
import ipaddress
import json
import math
import queue
import select
import socket
import ssl
import struct
import threading
import time
import sys
import zlib

VERSION = 1
MAX_INPUT = 2048
MAX_OUTPUT = 16384
MAX_STATE = 12288
MAX_PEERS = 32
MAX_SEQUENCE = (1 << 31) - 1
MAX_INBOX = 32
MAX_OUTBOX = 4
MAX_INPUT_RATE = 30
MAX_MESSAGE_RATE = 60
MAX_ACCEPT_RATE = 64
MAX_EVENTS = 128
JSON_DEPTH = 12
JSON_NODES = 4096
IO_POLL = .02
IO_TIMEOUT = .5
HANDSHAKE_TIMEOUT = 3.0


class ProtocolError(ValueError):
    """Invalid data or incompatible protocol."""


class RejectInput(ValueError):
    """Raise in an application input callback to refuse that input safely."""


def _int(value, lo, hi):
    return type(value) is int and lo <= value <= hi


def _json_tree(value, depth=0, budget=None):
    if budget is None:
        budget = [JSON_NODES]
    budget[0] -= 1
    if budget[0] < 0 or depth > JSON_DEPTH:
        raise ProtocolError("JSON complexity limit")
    t = type(value)
    if t is dict:
        for key, child in value.items():
            if type(key) is not str or len(key.encode("utf-8")) > 512:
                raise ProtocolError("invalid JSON key")
            _json_tree(child, depth + 1, budget)
    elif t is list:
        for child in value:
            _json_tree(child, depth + 1, budget)
    elif t is str:
        value.encode("utf-8", errors="strict")
    elif t is int:
        if not -(1 << 53) < value < (1 << 53):
            raise ProtocolError("JSON integer outside exact interoperable range")
    elif t is float:
        if not math.isfinite(value):
            raise ProtocolError("non-finite JSON number")
    elif t not in (bool, type(None)):
        raise ProtocolError("only JSON-native values are allowed")
    return value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ProtocolError("duplicate JSON key")
        result[key] = value
    return result


def _constant(_):
    raise ProtocolError("non-finite JSON number")


def _encode(value, limit):
    if type(value) is not dict:
        raise ProtocolError("message must be a JSON object")
    try:
        _json_tree(value)
        data = json.dumps(value, ensure_ascii=False, separators=(",", ":"),
                          allow_nan=False).encode("utf-8")
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ProtocolError("invalid JSON data") from error
    if not data or len(data) > limit:
        raise ProtocolError("message size limit")
    return data


def _decode(data, limit):
    if not data or len(data) > limit:
        raise ProtocolError("message size limit")
    try:
        result = json.loads(data.decode("utf-8", errors="strict"),
                            object_pairs_hook=_unique, parse_constant=_constant)
        if type(result) is not dict:
            raise ProtocolError("message must be a JSON object")
        return _json_tree(result)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise ProtocolError("invalid JSON message") from error


def _state_copy(value):
    # Reserve space/depth for the snapshot wrapper and peer/ack arrays.
    _json_tree(value, depth=1, budget=[JSON_NODES - 2 * MAX_PEERS - 32])
    return _decode(_encode(value, MAX_STATE), MAX_STATE)


def _frame(value, limit):
    data = _encode(value, limit)
    return struct.pack("!I", len(data)) + data


def _delta(previous, current):
    """Encode changed paths. A one-element record deletes a dictionary key."""
    changes = []
    def visit(a, b, path):
        if type(a) is dict and type(b) is dict:
            for key in a:
                if key not in b:
                    changes.append([path + [key]])
            for key, value in b.items():
                if key in a:
                    visit(a[key], value, path + [key])
                else:
                    changes.append([path + [key], value])
        elif type(a) is list and type(b) is list and len(a) == len(b):
            for i, value in enumerate(b):
                visit(a[i], value, path + [i])
        elif type(a) is not type(b) or a != b:
            changes.append([path, b])
    visit(previous, current, [])
    return changes


def _apply_delta(previous, records):
    if type(records) is not list:
        raise ProtocolError("invalid state changes")
    state = copy.deepcopy(previous)
    for change in records:
        if type(change) is not list or len(change) not in (1, 2):
            raise ProtocolError("invalid change")
        path = change[0]
        if type(path) is not list or not 1 <= len(path) <= JSON_DEPTH:
            raise ProtocolError("invalid state path")
        obj = state
        for i, key in enumerate(path):
            mapping = type(obj) is dict and type(key) is str
            item = type(obj) is list and _int(key, 0, len(obj)-1)
            if not (mapping or item):
                raise ProtocolError("invalid state key")
            if i+1 < len(path):
                if mapping and key not in obj:
                    raise ProtocolError("unknown state path")
                obj = obj[key]
            elif len(change) == 2:
                obj[key] = change[1]
            elif mapping and key in obj:
                del obj[key]
            else:
                raise ProtocolError("invalid state deletion")
    return _state_copy(state)


def _compress(frame):
    if len(frame) < 260:
        return frame
    body = b"\x00" + zlib.compress(frame[4:], 1)
    return struct.pack("!I", len(body)) + body if len(body)+4 < len(frame) else frame


def _unpack(body, limit):
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(body[1:], limit+1)
    except zlib.error as exc:
        raise ProtocolError("invalid compressed snapshot") from exc
    if len(raw)>limit or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ProtocolError("invalid compressed size")
    return raw


def _report_ms(value):
    renderer = sys.modules.get("tre")
    report = getattr(renderer, "_networkTime", None)
    if report is not None:
        report(value)


class _Parser:
    """Incremental length framing, never allocate based on unchecked size."""
    def __init__(self, limit, compression=False):
        self.compression = compression
        self.limit = limit
        self.buffer = bytearray()

    def feed(self, data):
        self.buffer.extend(data)
        while len(self.buffer) >= 4:
            size = struct.unpack_from("!I", self.buffer)[0]
            if not 0 < size <= self.limit:
                raise ProtocolError("invalid frame length")
            if len(self.buffer) < 4 + size:
                break
            body = bytes(self.buffer[4:4 + size])
            del self.buffer[:4 + size]
            if self.compression and body.startswith(b"\x00"):
                body = _unpack(body, self.limit)
            yield _decode(body, self.limit)
        if len(self.buffer) > self.limit + 4:
            raise ProtocolError("frame buffer limit")


def _read_exact(sock, size, deadline):
    output = bytearray()
    while len(output) < size:
        if time.monotonic() >= deadline:
            raise TimeoutError("handshake timeout")
        try:
            data = sock.recv(size - len(output))
        except socket.timeout:
            continue
        if not data:
            raise EOFError("connection closed")
        output.extend(data)
    return bytes(output)


def _read_handshake(sock, limit):
    deadline = time.monotonic() + HANDSHAKE_TIMEOUT
    size = struct.unpack("!I", _read_exact(sock, 4, deadline))[0]
    if not 0 < size <= limit:
        raise ProtocolError("invalid handshake frame")
    return _decode(_read_exact(sock, size, deadline), limit)


def _host(host):
    # Explicit numeric address avoids implicit DNS resolution and wildcard
    # exposure. A DNS certificate name can independently be supplied to TLS.
    if type(host) is not str:
        raise ValueError("host must be a literal IPv4/IPv6 address")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError as error:
        raise ValueError("host must be a literal IPv4/IPv6 address") from error
    if ip.is_unspecified or ip.is_multicast:
        raise ValueError("use an explicit unicast interface address")
    return str(ip), ip


def server_tls(certfile, keyfile, cafile):
    """Server context requiring a client certificate from the supplied CA."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile, keyfile)
    context.load_verify_locations(cafile=cafile)
    context.verify_mode = ssl.CERT_REQUIRED
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    return context


def client_tls(certfile, keyfile, cafile):
    """Client context verifying server certificate/hostname and presenting its own cert."""
    context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=cafile)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile, keyfile)
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    return context


def _security(ip, tls, allow_remote, server):
    if type(allow_remote) is not bool:
        raise TypeError("allow_remote must be a bool")
    if not ip.is_loopback and (not allow_remote or tls is None):
        raise ValueError("non-loopback networking requires explicit allow_remote=True and mutual TLS")
    if tls is not None:
        expected = ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT
        if (not isinstance(tls, ssl.SSLContext) or tls.protocol != expected or
                tls.verify_mode != ssl.CERT_REQUIRED or
                not (tls.verify_flags & ssl.VERIFY_X509_STRICT) or
                tls.minimum_version < ssl.TLSVersion.TLSv1_2 or
                (not server and not tls.check_hostname)):
            raise ValueError("use a TLS context with strict certificate verification and TLS >= 1.2")


def _readable(sock):
    if isinstance(sock, ssl.SSLSocket) and sock.pending():
        return True
    return bool(select.select([sock], [], [], IO_POLL)[0])


def _close_socket(sock):
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    try:
        sock.close()
    except OSError:
        pass


def _rate(times, limit, now):
    while times and times[0] <= now - 1:
        times.popleft()
    if len(times) >= limit:
        return False
    times.append(now)
    return True


class _Events:
    def __init__(self):
        self.lock = threading.Lock()
        self.events = deque()
        self.lost = 0

    def add(self, event):
        with self.lock:
            if event["type"] == "state" and self.events and self.events[-1]["type"] == "state":
                self.events[-1] = event   # latest snapshot only, render loop never blocks
                return
            if len(self.events) >= MAX_EVENTS:
                self.events.popleft()
                self.lost += 1
            self.events.append(event)

    def poll(self):
        with self.lock:
            result = list(self.events)
            self.events.clear()
            if self.lost:
                result.insert(0, {"type": "overflow", "discarded": self.lost})
                self.lost = 0
            return result


@dataclass
class _Peer:
    id: int
    sock: socket.socket
    inputs: queue.Queue = field(default_factory=lambda: queue.Queue(MAX_INBOX))
    outputs: queue.Queue = field(default_factory=lambda: queue.Queue(MAX_OUTBOX))
    ready: threading.Event = field(default_factory=threading.Event)
    admitted: threading.Event = field(default_factory=threading.Event)
    stop: threading.Event = field(default_factory=threading.Event)
    done: threading.Event = field(default_factory=threading.Event)
    worker: threading.Thread | None = None
    fingerprint: str | None = None
    reason: str = "closed"
    ack: int = 0
    delta: bool = False
    compression: bool = False
    request: dict | None = None
    room_id: int | None = None


class Server:
    """Authoritative fixed-tick game server; callbacks execute on one simulation thread.

    Callbacks receive a private state copy and return a replacement JSON dict
    or None to keep the old state. on_input(state, peer_id, payload),
    on_join(state, peer_id), on_leave(state, peer_id), on_tick(state, dt).
    Callback exceptions never publish partially mutated state.
    """
    def __init__(self, initial_state=None, *, on_input=None, on_join=None,
                 on_leave=None, on_tick=None, tick_rate=20, max_clients=8,
                 idle_timeout=15.0, on_inputs=None, send_rate=None,
                 deltas=False, compression=False):
        if not _int(tick_rate, 1, 60) or not _int(max_clients, 1, MAX_PEERS):
            raise ValueError("tick_rate must be 1..60 and max_clients 1..32")
        if type(idle_timeout) not in (int, float) or not 1 <= idle_timeout <= 120:
            raise ValueError("idle_timeout must be 1..120 seconds")
        if send_rate is None:
            send_rate = tick_rate
        if not _int(send_rate, 1, tick_rate):
            raise ValueError("send_rate must be an integer in 1..tick_rate")
        if on_inputs is not None and on_input is not None:
            raise ValueError("choose on_inputs or on_input")
        if type(deltas) is not bool or type(compression) is not bool:
            raise TypeError("deltas and compression must be bool")
        self.send_rate, self.deltas, self.compression = send_rate, deltas, compression
        self.batched = on_inputs is not None
        self.network_ms = 0.0
        self.sent_snapshots = self.delta_snapshots = self.compressed_snapshots = 0
        for f in (on_input, on_join, on_leave, on_tick, on_inputs):
            if f is not None and not callable(f):
                raise TypeError("callbacks must be callable")
        initial_state = {} if initial_state is None else initial_state
        self._state = _state_copy(initial_state)
        self._callbacks = (on_inputs if self.batched else on_input, on_join, on_leave, on_tick)
        self.tick_rate, self.max_clients = tick_rate, max_clients
        self.idle_timeout = float(idle_timeout)
        self._peers = {}
        self._lock = threading.Lock()
        self._state_lock = threading.Lock()
        self._stop = threading.Event()
        self._events = _Events()
        self._listener = None
        self._tls = None
        self._accept_thread = self._simulation_thread = None
        self._next_id = 1
        self._tick = 0
        self._snapshot = {"type": "state", "tick": 0, "players": [], "acks": {},
                          "state": self._state}
        self._previous = None
        self._phase = self._keyframe = 0
        self._accepting = True
        self._paused = False
        self._physics = None
        self._physics_owner = None
        self._host = None
        self.port = None
        self.host = None

    def start(self, port=0, *, host="127.0.0.1", tls=None, allow_remote=False):
        if self._host is not None or self._listener is not None or self._stop.is_set():
            raise RuntimeError("server already started or closed")
        if not _int(port, 0, 65535):
            raise ValueError("invalid port")
        host, address = _host(host)
        _security(address, tls, allow_remote, server=True)
        family = socket.AF_INET6 if address.version == 6 else socket.AF_INET
        listener = socket.socket(family, socket.SOCK_STREAM)
        try:
            if family == socket.AF_INET6:
                listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            listener.bind((host, port))
            listener.listen(self.max_clients)
            listener.settimeout(.2)
        except BaseException:
            listener.close()
            raise
        self._listener, self._tls = listener, tls
        self.port, self.host = listener.getsockname()[1], host
        self._simulation_thread = threading.Thread(target=self._simulate, name="TRE-server-tick", daemon=True)
        self._accept_thread = threading.Thread(target=self._accept, name="TRE-server-accept", daemon=True)
        self._simulation_thread.start()
        self._accept_thread.start()
        return self.port

    @property
    def running(self):
        return not self._stop.is_set() and (
            self._host.running if self._host is not None else self._listener is not None)

    def set_accepting(self, enabled):
        """Local only. Close admission while preserving existing players."""
        if type(enabled) is not bool:
            raise TypeError("enabled must be bool")
        with self._lock:
            self._accepting = enabled

    def pause(self, enabled=True):
        """Keep sending snapshots and heartbeats but reject commands and skip ticks."""
        if type(enabled) is not bool:
            raise TypeError("enabled must be bool")
        self._paused = enabled

    def kick(self, player_id):
        if not _int(player_id, 1, MAX_SEQUENCE):
            raise ValueError("invalid player id")
        with self._lock:
            peer = self._peers.get(player_id)
            if peer is None or peer.stop.is_set():
                return False
            peer.reason = "kicked"
            peer.stop.set()
            return True

    def status(self):
        with self._lock:
            peers = tuple(self._peers.values())
            accepting = self._accepting
        players = sorted(p.id for p in peers if p.admitted.is_set() and not p.stop.is_set())
        return {"running": self.running, "accepting": accepting, "paused": self._paused,
                "capacity": self.max_clients, "players": players, "reserved": len(peers),
                "tick": self._tick, "sent": self.sent_snapshots, "deltas": self.delta_snapshots,
                "compressed": self.compressed_snapshots, "network_ms": self.network_ms}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def _request(self, hello):
        # Plain servers keep the exact original handshake.
        return None

    def poll(self):
        return self._events.poll()

    def snapshot(self):
        with self._state_lock:
            return copy.deepcopy(self._snapshot)

    def _accept(self):
        attempts = deque()
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if not self._stop.is_set():
                    self._events.add({"type": "server_error", "error": "accept_failed"})
                    self._stop.set()
                break
            with self._lock:
                if (self._stop.is_set() or not self._accepting or len(self._peers) >= self.max_clients or
                        self._next_id > MAX_SEQUENCE or not _rate(attempts, MAX_ACCEPT_RATE, time.monotonic())):
                    conn.close()
                    continue
                try:
                    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                except OSError:
                    conn.close()
                    continue
                peer = _Peer(self._next_id, conn)
                self._next_id += 1
                self._peers[peer.id] = peer   # reserve before TLS handshake
                peer.worker = threading.Thread(target=self._peer_io, args=(peer,),
                                               name=f"TRE-peer-{peer.id}", daemon=True)
                try:
                    peer.worker.start()
                except RuntimeError:
                    self._peers.pop(peer.id, None)
                    conn.close()
                    self._events.add({"type": "server_error", "error": "worker_start"})

    def _peer_io(self, peer):
        sock = peer.sock
        try:
            sock.settimeout(HANDSHAKE_TIMEOUT)
            if self._tls is not None:
                sock = self._tls.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
                peer.sock = sock
                sock.do_handshake()
                cert = sock.getpeercert(binary_form=True)
                if not cert:
                    raise ProtocolError("client certificate required")
                peer.fingerprint = hashlib.sha256(cert).hexdigest()
            sock.settimeout(IO_TIMEOUT)
            hello = _read_handshake(sock, MAX_INPUT)
            requested = hello.pop("features", None) if "features" in hello else []
            if (type(requested) is not list or len(requested)>2 or
                    any(x not in ("delta","zlib") for x in requested)):
                raise ProtocolError("unknown snapshot features")
            peer.delta = self.deltas and "delta" in requested
            peer.compression = self.compression and "zlib" in requested
            peer.request = self._request(hello)
            if hello != {"type": "hello", "version": VERSION} or type(hello.get("version")) is not int:
                raise ProtocolError("protocol version/handshake mismatch")
            peer.ready.set()
            parser = _Parser(MAX_INPUT)
            last = time.monotonic()
            join_deadline = last + HANDSHAKE_TIMEOUT
            seq = 0
            input_times, message_times = deque(), deque()
            while not self._stop.is_set() and not peer.stop.is_set():
                now = time.monotonic()
                if now - last > self.idle_timeout or (not peer.admitted.is_set() and now > join_deadline):
                    peer.reason = "idle_or_join_timeout"
                    break
                for _ in range(MAX_OUTBOX):
                    try:
                        data = peer.outputs.get_nowait()
                    except queue.Empty:
                        break
                    sock.sendall(data)   # one IO thread owns this TLS socket
                if _readable(sock):
                    data = sock.recv(4096)
                    if not data:
                        peer.reason = "disconnect"
                        break
                    for msg in parser.feed(data):
                        now = time.monotonic()
                        if not peer.admitted.is_set() or not _rate(message_times, MAX_MESSAGE_RATE, now):
                            raise ProtocolError("early message or message rate limit")
                        last = now
                        if msg == {"type": "ping"}:
                            continue
                        if (set(msg) != {"type", "seq", "input"} or msg["type"] != "input" or
                                not _int(msg["seq"], 1, MAX_SEQUENCE) or msg["seq"] != seq + 1 or
                                type(msg["input"]) is not dict):
                            raise ProtocolError("invalid input or sequence")
                        if not _rate(input_times, MAX_INPUT_RATE, now):
                            raise ProtocolError("input rate limit")
                        seq = msg["seq"]
                        try:
                            peer.inputs.put_nowait((seq, msg["input"]))
                        except queue.Full as error:
                            raise ProtocolError("input queue limit") from error
        except ProtocolError:
            peer.reason = "invalid_protocol"
        except (TimeoutError, EOFError, OSError, ValueError):
            peer.reason = "connection_closed"
        finally:
            peer.stop.set()
            _close_socket(sock)
            peer.done.set()

    def _enqueue(self, peer, data):
        try:
            peer.outputs.put_nowait(data)
            return True
        except queue.Full:
            peer.reason = "slow_peer"
            peer.stop.set()
            return False

    def _callback(self, index, *args):
        callback = self._callbacks[index]
        if callback is None:
            return True
        try:
            result = callback(copy.deepcopy(self._state), *args)
            if result is not None:
                self._state = _state_copy(result)
            return True
        except RejectInput:
            return False
        except Exception as error:
            # Local callback failures are observable without disclosing details to peers.
            self._events.add({"type": "callback_error", "callback": ("input", "join", "leave", "tick")[index],
                              "error": type(error).__name__})
            return False

    def _broadcast(self, active, snapshot, previous):
        # TCP guarantees ordered delivery. Newcomers and periodic keyframes
        # get a full snapshot, regardless of the features other peers use.
        full = _frame(snapshot, MAX_OUTPUT)
        delta = full
        if previous and any(p.delta for p in active):
            change = {k:v for k,v in snapshot.items() if k != "state"}
            change.update(type="delta", base=previous["tick"],
                          changes=_delta(previous["state"], snapshot["state"]))
            try:
                encoded = _frame(change, MAX_OUTPUT)
                if len(encoded) < len(full):
                    delta = encoded
            except ProtocolError:
                pass  # A large patch may not fit. The full state already fits.
        compressed = {}
        for peer in active:
            if peer.stop.is_set():
                continue
            packet = delta if peer.delta else full
            is_delta = packet is not full
            if peer.compression:
                if is_delta not in compressed:
                    compressed[is_delta] = _compress(packet)
                packet = compressed[is_delta]
            if self._enqueue(peer, packet):
                self.sent_snapshots += 1
                self.delta_snapshots += int(is_delta)
                self.compressed_snapshots += int(packet[4] == 0)

    def _step(self, dt):
        """Advance one isolated room, including its own delta baseline and clock."""
        paused = self._paused or (self._host is not None and self._host._paused)
        commands = []
        active = []
        joined = False
        with self._lock:
            peers = tuple(self._peers.values())
        # Handshakes can finish out of ID order when rooms share a listener.
        for peer in sorted(peers, key=lambda p: p.id):
            if peer.done.is_set():
                if peer.admitted.is_set():
                    self._callback(2, peer.id)
                    self._events.add({"type": "leave", "id": peer.id, "reason": peer.reason})
                with self._lock:
                    self._peers.pop(peer.id, None)
                continue
            if peer.ready.is_set() and not peer.admitted.is_set() and not peer.stop.is_set():
                if not self._accepting or not self._callback(1, peer.id):
                    peer.reason = "join_rejected"
                    peer.stop.set()
                    continue
                peer.admitted.set()
                joined = True
                welcome = {"type": "welcome", "version": VERSION, "id": peer.id,
                           "heartbeat": max(.25, self.idle_timeout / 3)}
                if peer.room_id is not None:
                    welcome["room"] = peer.room_id
                self._enqueue(peer, _frame(welcome, MAX_OUTPUT))
                self._events.add({"type": "join", "id": peer.id, "certificate_sha256": peer.fingerprint})
            # Freeze membership when processing the join/leave callbacks.
            # A worker finishing mid-tick leaves at the next boundary.
            if peer.admitted.is_set():
                active.append(peer)
            if peer.admitted.is_set() and not peer.stop.is_set():
                for _ in range(8):  # fair, bounded work per peer each tick
                    try:
                        seq, payload = peer.inputs.get_nowait()
                    except queue.Empty:
                        break
                    if paused:
                        self._events.add({"type": "input_rejected", "id": peer.id, "seq": seq})
                    elif self.batched:
                        commands.append((peer.id, seq, payload))
                    elif not self._callback(0, peer.id, payload):
                        self._events.add({"type": "input_rejected", "id": peer.id, "seq": seq})
                    peer.ack = seq  # processed (accepted or rejected), not guaranteed applied
        if commands:
            keys = [(pid, seq) for pid, seq, _ in commands]
            if not self._callback(0, commands):
                for pid, seq in keys:
                    self._events.add({"type":"input_rejected","id":pid,"seq":seq})
        if not paused and not self._callback(3, dt):
            self._stop.set()
            return
        self._tick += 1
        # A callback always receives a private copy. Replacements
        # are detached by _state_copy, and snapshot() copies on read.
        state = self._state
        with self._state_lock:
            physics = self._physics
        if physics is not None:
            try:
                if "__tre_physics" in state:
                    raise ProtocolError("reserved physics field")
                state = _state_copy({**state, "__tre_physics": physics})
            except ProtocolError:
                self._events.add({"type": "physics_rejected", "tick": self._tick})
        snapshot = {"type": "state", "tick": self._tick, "players": [p.id for p in active],
                    "acks": {str(p.id): p.ack for p in active}, "state": state}
        with self._state_lock:
            self._snapshot = snapshot
        self._phase += self.send_rate
        due = self._phase >= self.tick_rate
        if due:
            self._phase -= self.tick_rate
        if active and (due or joined):
            if joined or self._tick >= self._keyframe:
                self._previous = None
                self._keyframe = self._tick + 2*self.tick_rate
            self._broadcast(active, snapshot, self._previous)
            self._previous = snapshot
        if not active:
            self._previous = None

    def _simulate(self):
        dt = 1.0 / self.tick_rate
        deadline = time.monotonic()
        try:
            while not self._stop.is_set():
                started = time.perf_counter()
                self._step(dt)
                self.network_ms = (time.perf_counter()-started)*1000
                _report_ms(self.network_ms)
                deadline = max(deadline + dt, time.monotonic())
                self._stop.wait(max(0, deadline - time.monotonic()))
        except Exception as error:
            self._events.add({"type": "server_error", "error": type(error).__name__})
            self._stop.set()
        finally:
            if self._listener is not None:
                self._listener.close()
            self._events.add({"type": "stopped"})

    def close(self):
        if self._host is not None:
            self._host.close_room(self.room_id)
            return
        self._stop.set()
        if self._listener is not None:
            self._listener.close()
        if self._accept_thread is not None:
            self._accept_thread.join(HANDSHAKE_TIMEOUT + 1)
        with self._lock:
            peers = tuple(self._peers.values())
        for peer in peers:
            peer.stop.set()
            _close_socket(peer.sock)
        deadline = time.monotonic() + HANDSHAKE_TIMEOUT + 1
        for peer in peers:
            if peer.worker is not None:
                peer.worker.join(max(0, deadline - time.monotonic()))
        if self._simulation_thread is not None:
            self._simulation_thread.join(max(0, deadline - time.monotonic()))
        threads = [self._accept_thread, self._simulation_thread] + [p.worker for p in peers]
        if any(t is not None and t.is_alive() for t in threads):
            raise TimeoutError("server shutdown timed out; callbacks must not block")
        with self._lock:
            self._peers.clear()


class Client:
    """Connect once outside render loop; nonblocking send_input()/poll()."""
    def __init__(self, sock, welcome, options):
        self.id = welcome["id"]
        self.room_id = welcome.get("room")
        self._physics_history = deque(maxlen=12)
        self._heartbeat = welcome["heartbeat"]
        self._options = options
        self._history = deque(maxlen=2)
        self._history_lock = threading.Lock()
        self._baseline = None
        self.network_ms = 0.0
        self._sock = sock
        self._stop = threading.Event()
        self._done = threading.Event()
        self._events = _Events()
        self._outbox = queue.Queue(MAX_INBOX)
        self._send_lock = threading.Lock()
        self._sequence = 0
        self._last_tick = 0
        self._last_ack = 0
        self._events.add({"type": "connected", "id": self.id})
        self._thread = threading.Thread(target=self._io, name="TRE-client-io", daemon=True)
        self._thread.start()

    @classmethod
    def connect(cls, port, *, host="127.0.0.1", tls=None, server_hostname=None, allow_remote=False,
                deltas=False, compression=False, interpolation=None, match=None):
        if type(deltas) is not bool or type(compression) is not bool:
            raise TypeError("deltas and compression must be bool")
        if interpolation is not None and (type(interpolation) is not str or not interpolation):
            raise ValueError("interpolation names the position field")
        if not _int(port, 1, 65535):
            raise ValueError("invalid port")
        host, address = _host(host)
        _security(address, tls, allow_remote, server=False)
        if server_hostname is not None and tls is None:
            raise ValueError("server_hostname requires TLS")
        sock = socket.create_connection((host, port), timeout=HANDSHAKE_TIMEOUT)
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if tls is not None:
                sock = tls.wrap_socket(sock, server_hostname=server_hostname or host)
            sock.settimeout(IO_TIMEOUT)
            hello = {"type": "hello", "version": VERSION}
            if match is not None:
                if type(match) is not dict:
                    raise ValueError("match must be a dict")
                match = copy.deepcopy(match)
                hello["match"] = match
            if deltas or compression:
                hello["features"] = [name for name, on in (("delta",deltas),("zlib",compression)) if on]
            sock.sendall(_frame(hello, MAX_INPUT))
            welcome = _read_handshake(sock, MAX_OUTPUT)
            keys = {"type", "version", "id", "heartbeat"}
            if match is not None:
                keys.add("room")
                if not _int(welcome.get("room"), 1, MAX_SEQUENCE):
                    raise ProtocolError("invalid room")
            if (set(welcome) != keys or welcome["type"] != "welcome" or
                    type(welcome["version"]) is not int or welcome["version"] != VERSION or
                    not _int(welcome["id"], 1, MAX_SEQUENCE) or
                    type(welcome["heartbeat"]) not in (int, float) or not .25 <= welcome["heartbeat"] <= 40):
                raise ProtocolError("invalid server welcome")
            return cls(sock, welcome, dict(port=port, host=host, tls=tls, server_hostname=server_hostname,
                                           allow_remote=allow_remote, deltas=deltas,
                                           compression=compression, interpolation=interpolation, match=match))
        except BaseException:
            _close_socket(sock)
            raise

    @property
    def connected(self):
        return not self._stop.is_set() and not self._done.is_set()

    def send_input(self, payload):
        """Queue a JSON object, return its sequence. Never wait for network IO."""
        if type(payload) is not dict:
            raise ProtocolError("input must be a JSON object")
        with self._send_lock:
            if not self.connected:
                raise ConnectionError("client disconnected")
            if self._sequence >= MAX_SEQUENCE:
                raise ConnectionError("sequence exhausted; reconnect")
            seq = self._sequence + 1
            data = _frame({"type": "input", "seq": seq, "input": payload}, MAX_INPUT)
            try:
                self._outbox.put_nowait(data)
            except queue.Full as error:
                raise BufferError("client input queue full") from error
            self._sequence = seq
            return seq

    def _validate_snapshot(self, msg):
        if msg.get("type") == "delta":
            if (not self._options["deltas"] or self._baseline is None or
                    set(msg) != {"type","players","acks","tick","base","changes"} or
                    not _int(msg["base"],self._last_tick,self._last_tick)):
                raise ProtocolError("invalid delta baseline")
            msg.pop("base")
            msg["state"] = _apply_delta(self._baseline,msg.pop("changes"))
            msg["type"] = "state"
        if (set(msg) != {"type", "tick", "players", "acks", "state"} or msg["type"] != "state" or
                not _int(msg["tick"], self._last_tick + 1, (1 << 53) - 1) or
                type(msg["players"]) is not list or not 1 <= len(msg["players"]) <= MAX_PEERS or
                type(msg["acks"]) is not dict or type(msg["state"]) is not dict):
            raise ProtocolError("invalid snapshot")
        ids = msg["players"]
        if (not all(_int(id, 1, MAX_SEQUENCE) for id in ids) or ids != sorted(set(ids)) or self.id not in ids or
                set(msg["acks"]) != {str(id) for id in ids} or
                not all(_int(ack, 0, MAX_SEQUENCE) for ack in msg["acks"].values())):
            raise ProtocolError("invalid snapshot membership")
        with self._send_lock:
            if not self._last_ack <= msg["acks"][str(self.id)] <= self._sequence:
                raise ProtocolError("invalid input acknowledgement")
        self._last_ack = msg["acks"][str(self.id)]
        self._last_tick = msg["tick"]
        if self._options["deltas"] or self._options["interpolation"]:
            # Never expose the base for the next patch to mutable poll results.
            self._baseline = copy.deepcopy(msg["state"])
            if self._options["interpolation"]:
                with self._history_lock:
                    self._history.append((time.monotonic(),self._baseline))
        if "__tre_physics" in msg["state"]:
            with self._history_lock:
                self._physics_history.append((time.monotonic(), copy.deepcopy(msg["state"]["__tre_physics"]), msg["tick"]))
        else:
            with self._history_lock:
                self._physics_history.clear()
        self._events.add(msg)

    def sample(self):
        """Smooth remote numeric position vectors one received period behind."""
        field = self._options["interpolation"]
        if not field:
            raise ValueError("supply interpolation='positions' when connecting")
        with self._history_lock:
            history = tuple(self._history)
        if not history:
            return {}
        end, current = history[-1]
        positions = current.get(field, {})
        if not isinstance(positions,dict):
            return {}
        result = copy.deepcopy(positions)
        start, old = history[0]
        previous = old.get(field,{})
        if end<=start or not isinstance(previous,dict):
            return result
        alpha = min(1.,max(0.,(time.monotonic()-end)/(end-start)))
        for key, point in positions.items():
            before = previous.get(key)
            if (key != str(self.id) and isinstance(point,list) and isinstance(before,list)
                    and len(point)==len(before) and len(point) in (2,3)
                    and all(type(x) in (int,float) for x in point+before)):
                result[key] = [(1-alpha)*a+alpha*b for a,b in zip(before,point)]
        return result

    def _io(self):
        reason = "closed"
        try:
            parser = _Parser(MAX_OUTPUT, self._options["compression"])
            last_send = last_read = time.monotonic()
            while not self._stop.is_set():
                now = time.monotonic()
                if now - last_read > max(3.0, self._heartbeat * 3):
                    reason = "server_timeout"
                    break
                for _ in range(MAX_OUTBOX):
                    try:
                        data = self._outbox.get_nowait()
                    except queue.Empty:
                        break
                    self._sock.sendall(data)
                    last_send = time.monotonic()
                if now - last_send >= self._heartbeat:
                    self._sock.sendall(_frame({"type": "ping"}, MAX_INPUT))
                    last_send = time.monotonic()
                if _readable(self._sock):
                    data = self._sock.recv(4096)
                    if not data:
                        reason = "server_closed"
                        break
                    started = time.perf_counter()
                    for msg in parser.feed(data):
                        self._validate_snapshot(msg)
                        self.network_ms = (time.perf_counter()-started)*1000
                        _report_ms(self.network_ms)
                        last_read = time.monotonic()
        except ProtocolError:
            reason = "invalid_server_protocol"
        except (OSError, TimeoutError, EOFError, ValueError):
            reason = "connection_closed"
        finally:
            # For a peer-initiated disconnect, publish the event before
            # exposing connected=False to the render loop. Explicit close()
            # joins this thread before it returns.
            self._events.add({"type": "disconnected", "reason": reason})
            self._stop.set()
            _close_socket(self._sock)
            self._done.set()

    def poll(self):
        """Return connected/state/disconnected events, coalescing unconsumed snapshots."""
        return self._events.poll()

    def close(self):
        self._stop.set()
        _close_socket(self._sock)
        self._thread.join(HANDSHAKE_TIMEOUT + 1)
        if self._thread.is_alive():
            raise TimeoutError("client shutdown timed out")

    def reconnect(self):
        """Close old connection and return a fresh Client; no account/session resumption."""
        self.close()
        return type(self).connect(**self._options)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

def _default_gateway(host):
    """Resolve the local interface's gateway from the routing table without sending a probe."""
    if sys.platform.startswith("linux"):
        import fcntl
        routes = []
        with open("/proc/net/route", encoding="ascii") as table, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            next(table, None)
            for row in table:
                name, target, router, flags, _, _, cost, mask, *_ = row.split()
                if int(target,16) or int(mask,16) or int(flags,16)&3 != 3:
                    continue
                try:
                    # SIOCGIFADDR, sockaddr_in.sin_addr at byte 20.
                    info = fcntl.ioctl(sock, 0x8915, struct.pack("256s",name.encode()))
                except OSError:
                    continue
                if socket.inet_ntoa(info[20:24]) == host:
                    routes.append((int(cost),socket.inet_ntoa(struct.pack("=I",int(router,16)))))
        if routes:
            return min(routes)[1]
    if sys.platform == "win32":
        import ctypes as c
        route = (c.c_uint32*14)()
        # GetBestRoute only consults the local IP table.
        address = lambda ip: struct.unpack("=I",socket.inet_aton(ip))[0]
        lookup = c.windll.iphlpapi.GetBestRoute
        lookup.argtypes = [c.c_uint32,c.c_uint32,c.POINTER(c.c_uint32)]
        if not lookup(address("192.0.2.1"),address(host),route) and route[3]:
            return socket.inet_ntoa(struct.pack("=I",route[3]))
    raise OSError("No gateway for this interface. Supply gateway= with its local IPv4 address")


class _PortMapping:
    """RFC 6886. Only the caller's listening TCP port, with a finite lifetime."""
    def __init__(self, host, port, gateway=None):
        address = ipaddress.IPv4Address(gateway or _default_gateway(host))
        if not address.is_private or address.is_multicast or address.is_unspecified or address.is_loopback:
            raise ValueError("Expected the private IPv4 address of the local gateway")
        self.host, self.port, self.router = host, port, (str(address),5351)
        self._stop = threading.Event()
        self._thread = None
        self._assigned = 0
        self.endpoint = None
        self.error = None

    def _exchange(self, opcode, data, size):
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind((self.host,0))
            sock.connect(self.router)
            for timeout in (.25,.5,1.):
                sock.settimeout(timeout)
                sock.send(bytes((0,opcode))+data)
                try:
                    response = sock.recv(64)
                except socket.timeout:
                    continue
                if len(response)<8 or response[:2]!=bytes((0,128+opcode)):
                    raise OSError("Invalid NAT-PMP gateway response")
                result = int.from_bytes(response[2:4],"big")
                if result:
                    raise OSError(f"NAT-PMP gateway refused operation ({result})")
                if len(response)!=size:
                    raise OSError("Invalid NAT-PMP reply length")
                return response[8:]
        raise TimeoutError("No NAT-PMP reply from the configured gateway")

    def _map(self, seconds):
        request = struct.pack("!HHHI",0,self.port,self._assigned if seconds else 0,seconds)
        local, public, lifetime = struct.unpack("!HHI",self._exchange(2,request,16))
        if local!=self.port or (seconds and (not public or not lifetime)) or (not seconds and lifetime):
            raise OSError("Inconsistent NAT-PMP TCP lease")
        self._assigned = public if seconds else 0
        return lifetime

    def _renew(self):
        address = socket.inet_ntoa(self._exchange(0,b"",12))
        lifetime = self._map(3600)
        self.endpoint = address,self._assigned
        self.error = None
        return lifetime*.5

    def _worker(self, delay):
        while not self._stop.wait(delay):
            try:
                delay = self._renew()
            except OSError as exc:
                self.error, self.endpoint = str(exc), None
                delay = 15.

    def start(self):
        delay = self._renew()
        self._thread = threading.Thread(target=self._worker,args=(delay,),daemon=True,name="TRE-NAT-PMP")
        self._thread.start()

    def close(self):
        self._stop.set()
        if self._thread is not None and self._thread.ident is not None:
            self._thread.join()
        if self._assigned:
            try:
                self._map(0)
            except OSError as exc:
                self.error = str(exc)
        self.endpoint = None
