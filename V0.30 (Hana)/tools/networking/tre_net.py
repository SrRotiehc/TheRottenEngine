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


class _Parser:
    """Incremental length framing, never allocate based on unchecked size."""
    def __init__(self, limit):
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


class Server:
    """Authoritative fixed-tick game server; callbacks execute on one simulation thread.

    Callbacks receive a private state copy and return a replacement JSON dict
    or None to keep the old state. on_input(state, peer_id, payload),
    on_join(state, peer_id), on_leave(state, peer_id), on_tick(state, dt).
    Callback exceptions never publish partially mutated state.
    """
    def __init__(self, initial_state=None, *, on_input=None, on_join=None,
                 on_leave=None, on_tick=None, tick_rate=20, max_clients=8,
                 idle_timeout=15.0):
        if not _int(tick_rate, 1, 60) or not _int(max_clients, 1, MAX_PEERS):
            raise ValueError("tick_rate must be 1..60 and max_clients 1..32")
        if type(idle_timeout) not in (int, float) or not 1 <= idle_timeout <= 120:
            raise ValueError("idle_timeout must be 1..120 seconds")
        for f in (on_input, on_join, on_leave, on_tick):
            if f is not None and not callable(f):
                raise TypeError("callbacks must be callable")
        initial_state = {} if initial_state is None else initial_state
        self._state = _state_copy(initial_state)
        self._callbacks = (on_input, on_join, on_leave, on_tick)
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
                          "state": copy.deepcopy(self._state)}
        self.port = None
        self.host = None

    def start(self, port=0, *, host="127.0.0.1", tls=None, allow_remote=False):
        if self._listener is not None or self._stop.is_set():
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
        return self._listener is not None and not self._stop.is_set()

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
                if (self._stop.is_set() or len(self._peers) >= self.max_clients or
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

    def _simulate(self):
        dt = 1.0 / self.tick_rate
        deadline = time.monotonic()
        try:
            while not self._stop.is_set():
                with self._lock:
                    peers = tuple(self._peers.values())
                for peer in peers:
                    if peer.done.is_set():
                        if peer.admitted.is_set():
                            self._callback(2, peer.id)
                            self._events.add({"type": "leave", "id": peer.id, "reason": peer.reason})
                        with self._lock:
                            self._peers.pop(peer.id, None)
                        continue
                    if peer.ready.is_set() and not peer.admitted.is_set() and not peer.stop.is_set():
                        if not self._callback(1, peer.id):
                            peer.reason = "join_rejected"
                            peer.stop.set()
                            continue
                        peer.admitted.set()
                        self._enqueue(peer, _frame({"type": "welcome", "version": VERSION, "id": peer.id,
                                                   "heartbeat": max(.25, self.idle_timeout / 3)}, MAX_OUTPUT))
                        self._events.add({"type": "join", "id": peer.id, "certificate_sha256": peer.fingerprint})
                    if peer.admitted.is_set() and not peer.stop.is_set():
                        for _ in range(8):  # fair, bounded work per peer each tick
                            try:
                                seq, payload = peer.inputs.get_nowait()
                            except queue.Empty:
                                break
                            if not self._callback(0, peer.id, payload):
                                self._events.add({"type": "input_rejected", "id": peer.id, "seq": seq})
                            peer.ack = seq  # processed (accepted or rejected), not guaranteed applied
                if not self._callback(3, dt):
                    self._stop.set()
                    break
                active = [p for p in peers if p.admitted.is_set() and not p.done.is_set()]
                self._tick += 1
                snapshot = {"type": "state", "tick": self._tick, "players": [p.id for p in active],
                            "acks": {str(p.id): p.ack for p in active}, "state": copy.deepcopy(self._state)}
                data = _frame(snapshot, MAX_OUTPUT)
                with self._state_lock:
                    self._snapshot = snapshot
                for peer in active:
                    if not peer.stop.is_set():
                        self._enqueue(peer, data)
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
        self._heartbeat = welcome["heartbeat"]
        self._options = options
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
    def connect(cls, port, *, host="127.0.0.1", tls=None, server_hostname=None, allow_remote=False):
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
            sock.sendall(_frame({"type": "hello", "version": VERSION}, MAX_INPUT))
            welcome = _read_handshake(sock, MAX_OUTPUT)
            if (set(welcome) != {"type", "version", "id", "heartbeat"} or welcome["type"] != "welcome" or
                    type(welcome["version"]) is not int or welcome["version"] != VERSION or
                    not _int(welcome["id"], 1, MAX_SEQUENCE) or
                    type(welcome["heartbeat"]) not in (int, float) or not .25 <= welcome["heartbeat"] <= 40):
                raise ProtocolError("invalid server welcome")
            return cls(sock, welcome, dict(port=port, host=host, tls=tls, server_hostname=server_hostname,
                                           allow_remote=allow_remote))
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
        self._events.add(msg)

    def _io(self):
        reason = "closed"
        try:
            parser = _Parser(MAX_OUTPUT)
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
                    for msg in parser.feed(data):
                        self._validate_snapshot(msg)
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
