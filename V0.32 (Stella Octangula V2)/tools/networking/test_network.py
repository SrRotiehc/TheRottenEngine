"""Real local TCP/TLS integration; no external endpoint or public listener."""
import queue
import threading
from pathlib import Path
import socket
import ssl
import struct
import subprocess
import tempfile
import time
import unittest

from grid_demo import create_server, wait_state
from tre_net import (Client, Server, ProtocolError, RejectInput, server_tls, client_tls,
                     MAX_INPUT, MAX_INPUT_RATE, MAX_OUTPUT, MAX_STATE, MAX_EVENTS,
                     _encode, _decode, _frame, _read_handshake, _Parser, _Events, _state_copy, _Peer, MAX_INBOX, MAX_OUTBOX, VERSION)


def until(predicate, timeout=4):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = predicate()
        if result:
            return result
        time.sleep(.01)
    raise AssertionError("condition timed out")


def raw(port, hello=True):
    sock = socket.create_connection(("127.0.0.1", port), timeout=2)
    sock.settimeout(1)
    if hello:
        sock.sendall(_frame({"type": "hello", "version": VERSION}, MAX_INPUT))
        welcome = _read_handshake(sock, MAX_OUTPUT)
        assert welcome["type"] == "welcome"
    return sock


def closed(sock):
    sock.settimeout(.1)
    end = time.monotonic() + 3
    while time.monotonic() < end:
        try:
            if not sock.recv(4096):
                return True
        except socket.timeout:
            pass
        except (ConnectionResetError, BrokenPipeError):
            return True
    return False


class NetworkingTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server()
        self.port = self.server.start()
        self.clients = []

    def tearDown(self):
        for client in self.clients:
            client.close()
        self.server.close()

    def connect(self, **kwargs):
        client = Client.connect(self.port, **kwargs)
        self.clients.append(client)
        return client

    def test_two_clients_authority_and_rejoin(self):
        a, b = self.connect(), self.connect()
        wait_state(a, lambda e: len(e["players"]) == 2)
        wait_state(b, lambda e: len(e["players"]) == 2)
        seq_a = a.send_input({"dx": 1, "dz": 0})
        seq_b = b.send_input({"dx": 0, "dz": -1})
        expected = {str(a.id): [1, 0], str(b.id): [0, -1]}
        pred = lambda e: e["state"]["positions"] == expected and e["acks"] == {str(a.id): seq_a, str(b.id): seq_b}
        self.assertEqual(wait_state(a, pred)["state"], wait_state(b, pred)["state"])
        # Application-level invalid input cannot assign its position or anyone else's.
        seq = a.send_input({"dx": 1, "dz": 0, "x": 999})
        result = wait_state(a, lambda e: e["acks"][str(a.id)] == seq)
        self.assertEqual(result["state"]["positions"], expected)
        old = b.id
        b.close()
        wait_state(a, lambda e: e["players"] == [a.id])
        c = b.reconnect()
        self.clients.append(c)
        self.assertNotEqual(c.id, old)
        result = wait_state(a, lambda e: c.id in e["players"])
        self.assertEqual(result["state"]["positions"][str(c.id)], [0, 0])
        self.assertEqual(result["state"]["positions"][str(a.id)], [1, 0])

    def test_server_heartbeat_and_close(self):
        server = Server(idle_timeout=1)
        port = server.start()
        try:
            with Client.connect(port) as c:
                wait_state(c, lambda _: True)
                time.sleep(1.5)   # automatic heartbeat prevents idle timeout
                self.assertTrue(c.connected)
                self.assertTrue(wait_state(c, lambda _: True))
                server.close()
                until(lambda: not c.connected)
                self.assertTrue(any(e["type"] == "disconnected" for e in c.poll()))
            self.assertFalse(server._peers)
            self.assertFalse(server._accept_thread.is_alive())
            self.assertFalse(server._simulation_thread.is_alive())
        finally:
            server.close()

    def test_invalid_frames_and_version(self):
        a = self.connect()
        for payload in (struct.pack("!I", MAX_INPUT + 1),
                        _frame({"type": "input", "seq": 2, "input": {}}, MAX_INPUT),
                        _frame({"type": "input", "seq": True, "input": {}}, MAX_INPUT),
                        _frame({"type": "input", "seq": 1, "input": {}, "id": a.id}, MAX_INPUT),
                        struct.pack("!I", 13) + b'{"x":1,"x":2}',
                        struct.pack("!I", 1) + b'\xff'):
            with raw(self.port) as sock:
                sock.sendall(payload)
                self.assertTrue(closed(sock))
            # An older snapshot can still be queued when the socket closes.
            boundary = self.server.snapshot()["tick"]
            after = wait_state(a, lambda e: e["tick"] > boundary and e["players"] == [a.id])
            self.assertEqual(after["state"]["positions"], {str(a.id): [0, 0]})
        for version in (False, True, VERSION+1):
            with raw(self.port, False) as sock:
                sock.sendall(_frame({"type": "hello", "version": version}, MAX_INPUT))
                self.assertTrue(closed(sock))
        self.assertEqual(wait_state(a, lambda _: True)["state"]["positions"], {str(a.id): [0, 0]})
        with self.assertRaises(ProtocolError):
            a.send_input({"large": "x" * MAX_INPUT})

    def test_rate_and_connection_cap(self):
        with raw(self.port) as sock:
            sock.sendall(b"".join(_frame({"type": "input", "seq": i, "input": {"dx":0,"dz":1}}, MAX_INPUT)
                                  for i in range(1, MAX_INPUT_RATE + 2)))
            self.assertTrue(closed(sock))
        # All admission slots reserve before authentication/hello.
        limited = Server(max_clients=1)
        port = limited.start()
        try:
            with raw(port, False) as pending:
                until(lambda: len(limited._peers) == 1)
                with self.assertRaises((OSError, EOFError, TimeoutError, ProtocolError)):
                    Client.connect(port)
            until(lambda: not limited._peers)
            with Client.connect(port) as c:
                self.assertTrue(wait_state(c, lambda _: True))
        finally:
            limited.close()

    def test_idle_and_partial_handshake_cleanup(self):
        server = Server(idle_timeout=1)
        port = server.start()
        try:
            with raw(port) as s:
                self.assertTrue(closed(s))
            with raw(port, False) as s:
                s.sendall(b'\x00')
                until(lambda: bool(server._peers))
                server.close()
                self.assertTrue(closed(s))
            self.assertFalse(server._peers)
        finally:
            server.close()

    def test_transactional_callback_and_complexity(self):
        def bad(state, player, payload):
            state["counter"] = 99
            if payload.get("huge"):
                return {"x": "x" * MAX_STATE}
            raise RejectInput()
        server = Server({"counter": 7}, on_input=bad)
        port = server.start()
        try:
            with Client.connect(port) as c:
                for payload in ({}, {"huge": True}):
                    seq = c.send_input(payload)
                    e = wait_state(c, lambda e: e["acks"][str(c.id)] == seq)
                    self.assertEqual(e["state"], {"counter": 7})
                s = server.snapshot()
                s["state"]["counter"] = -1
                self.assertEqual(server.snapshot()["state"]["counter"], 7)
        finally:
            server.close()
        with self.assertRaises(ProtocolError):
            _encode({"x": float("inf")}, MAX_INPUT)
        with self.assertRaises(ProtocolError):
            _decode(b'{"a":1,"a":2}', MAX_INPUT)
        with self.assertRaises(ProtocolError):
            _state_copy({"x": [0] * 4096})
        parser = _Parser(MAX_INPUT)
        f = _frame({"type": "ping"}, MAX_INPUT)
        self.assertEqual(list(parser.feed(f[:3])), [])
        self.assertEqual(list(parser.feed(f[3:])), [{"type": "ping"}])
        with self.assertRaises(ProtocolError):
            list(parser.feed(struct.pack("!I", MAX_INPUT + 1)))
        events = _Events()
        for i in range(MAX_EVENTS + 12):
            events.add({"type":"note", "i": i})
        result = events.poll()
        self.assertEqual(len(result), MAX_EVENTS + 1)
        self.assertEqual(result[0], {"type":"overflow", "discarded":12})
        for i in range(MAX_EVENTS + 12):
            events.add({"type":"state", "tick": i})
        self.assertEqual(events.poll(), [{"type":"state", "tick": MAX_EVENTS + 11}])

    def test_pending_queue_limits(self):
        # Deterministic capacity tests do not rely on OS socket buffer sizes.
        with socket.socket() as sock:
            peer = _Peer(1, sock)
            for _ in range(MAX_OUTBOX):
                self.assertTrue(self.server._enqueue(peer, b"bounded"))
            self.assertFalse(self.server._enqueue(peer, b"overflow"))
            self.assertTrue(peer.stop.is_set())
            self.assertEqual(peer.reason, "slow_peer")
            self.assertEqual(peer.outputs.qsize(), MAX_OUTBOX)
        client = object.__new__(Client)
        client._stop, client._done = threading.Event(), threading.Event()
        client._send_lock = threading.Lock()
        client._sequence = 0
        client._outbox = queue.Queue(MAX_INBOX)
        for i in range(MAX_INBOX):
            self.assertEqual(client.send_input({"move": i}), i+1)
        with self.assertRaises(BufferError):
            client.send_input({"move": 999})
        self.assertEqual(client._sequence, MAX_INBOX)
        self.assertEqual(client._outbox.qsize(), MAX_INBOX)

    def test_remote_guard(self):
        for h in ("0.0.0.0", "::", "239.0.0.1", "192.0.2.1", "localhost"):
            server = Server()
            with self.assertRaises(ValueError):
                server.start(host=h)
            server.close()
        # Non-loopback guards run before any socket is created or connected.
        with self.assertRaises(ValueError):
            Client.connect(8765, host="192.0.2.1", allow_remote=True)
        with self.assertRaises(ValueError):
            Server().start(host="192.0.2.1", allow_remote=True)


class TlsTests(unittest.TestCase):
    def test_mutual_tls_loopback(self):
        with tempfile.TemporaryDirectory(prefix="tre-tls-test-") as folder:
            p = Path(folder)
            # Local disposable CA and certificates; never contact any CA/server.
            def openssl(*args):
                subprocess.run(["openssl", *args], cwd=p, check=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            openssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=TRE test CA",
                    "-keyout", "ca.key", "-out", "ca.pem",
                    "-addext", "basicConstraints=critical,CA:TRUE",
                    "-addext", "keyUsage=critical,keyCertSign,cRLSign",
                    "-addext", "subjectKeyIdentifier=hash")
            for name, usage in (("server", "serverAuth"), ("client", "clientAuth")):
                openssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", f"/CN=TRE {name}",
                        "-keyout", f"{name}.key", "-out", f"{name}.csr")
                (p/f"{name}.ext").write_text("basicConstraints=critical,CA:FALSE\n" +
                    "keyUsage=critical,digitalSignature,keyEncipherment\nsubjectKeyIdentifier=hash\nauthorityKeyIdentifier=keyid,issuer\n" +
                    f"extendedKeyUsage={usage}\n" +
                    ("subjectAltName=IP:127.0.0.1,DNS:localhost\n" if name == "server" else ""))
                openssl("x509", "-req", "-in", f"{name}.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial",
                        "-days", "1", "-extfile", f"{name}.ext", "-out", f"{name}.pem")
                (p/f"{name}.key").chmod(0o600)
            st = server_tls(p/"server.pem", p/"server.key", p/"ca.pem")
            ct = client_tls(p/"client.pem", p/"client.key", p/"ca.pem")
            from tre_host import MatchHost, find_match
            with MatchHost() as rooms:
                endpoint = rooms.start(tls=st)
                with find_match(endpoint,tls=ct,server_hostname="localhost") as matched:
                    self.assertEqual(matched.room_id,1)
                    self.assertEqual(wait_state(matched,lambda e:True)["players"],[matched.id])
            server = create_server()
            port = server.start(tls=st)
            try:
                with Client.connect(port, tls=ct) as a, Client.connect(port, tls=ct, server_hostname="localhost") as b:
                    a.send_input({"dx":1,"dz":0})
                    b.send_input({"dx":0,"dz":-1})
                    expected = {str(a.id):[1,0],str(b.id):[0,-1]}
                    pred = lambda e: e["state"]["positions"] == expected
                    self.assertEqual(wait_state(a,pred)["state"],wait_state(b,pred)["state"])
                    events=server.poll()
                    joined=[e for e in events if e["type"]=="join"]
                    self.assertEqual(len(joined),2)
                    self.assertTrue(all(len(e["certificate_sha256"])==64 for e in joined))
                    with self.assertRaises((ssl.SSLError, OSError, EOFError, TimeoutError)):
                        Client.connect(port,tls=ct,server_hostname="wrong.invalid")
                    untrusted=ssl.create_default_context()
                    untrusted.minimum_version=ssl.TLSVersion.TLSv1_2
                    untrusted.load_cert_chain(p/"client.pem",p/"client.key")
                    untrusted.verify_flags |= ssl.VERIFY_X509_STRICT
                    with self.assertRaises((ssl.SSLError, OSError, EOFError, TimeoutError)):
                        Client.connect(port,tls=untrusted)
                    no_cert=ssl.create_default_context(cafile=str(p/"ca.pem"))
                    no_cert.minimum_version=ssl.TLSVersion.TLSv1_2
                    no_cert.verify_flags |= ssl.VERIFY_X509_STRICT
                    with self.assertRaises((ssl.SSLError, OSError, EOFError, TimeoutError, ProtocolError)):
                        Client.connect(port,tls=no_cert)
                    with self.assertRaises((ssl.SSLError, OSError, EOFError, TimeoutError, ProtocolError)):
                        Client.connect(port)
                    self.assertEqual(wait_state(a,pred)["state"], {"positions": expected})
                    print("TRE_MUTUAL_TLS_TWO_CLIENTS_OK")
            finally:
                server.close()


class NetworkPerformance(unittest.TestCase):
    def test_changes(self):
        from tre_net import _delta, _apply_delta, _compress
        a = {"m": [1, 2, None], "items": {"old":True}, "other":"purple"*250}
        b = {"m": [1, 3, None], "items": {"new":None}, "other":"purple"*250}
        self.assertEqual(_apply_delta(a,_delta(a,b)),b)
        self.assertEqual(a["m"][1],2)
        packet = _compress(_frame(b,MAX_OUTPUT))
        self.assertEqual(packet[4],0)
        self.assertEqual(list(_Parser(MAX_OUTPUT,True).feed(packet)),[b])
        with self.assertRaises(ProtocolError):
            list(_Parser(MAX_OUTPUT).feed(packet))
        with self.assertRaises(ProtocolError):
            _apply_delta(a,[[["items","missing"]]])
        with self.assertRaises(ValueError):
            Server(tick_rate=10,send_rate=20)

    def test_leave_during_tick(self):
        # A transport thread can finish while on_tick is running.
        peer = _Peer(1, None)
        peer.admitted.set()
        def tick(state, dt):
            peer.stop.set()
            peer.done.set()
            server._stop.set()
        server = Server({"positions":{"1":[1,2]}}, on_tick=tick)
        server._peers[1] = peer
        server._simulate()
        snap = server.snapshot()
        self.assertEqual(snap["players"], [1])
        self.assertEqual(snap["acks"], {"1":0})
        self.assertIn("1",snap["state"]["positions"])

    def test_mixed_clients(self):
        batches = []
        def group(state,commands):
            batches.append(len(commands))
            for pid,seq,value in commands:
                state["positions"][str(pid)][0]+=value["x"]
            return state
        def join(state,pid):
            state["positions"][str(pid)]=[0,0]
            return state
        s = Server({"pad":"abcd"*1000,"positions":{}},on_inputs=group,on_join=join,
                   tick_rate=30,send_rate=10,deltas=True,compression=True)
        port=s.start()
        try:
            with Client.connect(port,compression=True,deltas=True,interpolation="positions") as c, Client.connect(port) as old:
                first=wait_state(c,lambda event:len(event["players"])==2)
                first["state"]["pad"]="local edit"
                for _ in range(4):
                    old.send_input({"x":1})
                check=lambda event:event["state"]["positions"].get(str(old.id))==[4,0]
                new=wait_state(c,check)
                legacy=wait_state(old,check)
                self.assertEqual(new["state"],legacy["state"])
                self.assertEqual(sum(batches),4)
                self.assertGreater(s.delta_snapshots,0)
                self.assertGreater(s.compressed_snapshots,0)
                self.assertGreater(s.network_ms,0)
                self.assertIn(str(old.id),c.sample())
                self.assertGreater(new["tick"],first["tick"])
        finally:
            s.close()

    def test_smooth_remote_only(self):
        from unittest.mock import patch
        from collections import deque
        dummy=Client.__new__(Client)
        dummy.id=1
        dummy._options={"interpolation":"p"}
        dummy._history_lock=threading.Lock()
        dummy._history=deque([(1.,{"p":{"1":[0,0],"2":[0,4]}}),(2.,{"p":{"1":[8,6],"2":[4,6]}})])
        with patch("time.monotonic",return_value=2.5):
            self.assertEqual(dummy.sample(),{"1":[8,6],"2":[2.,5.]})


if __name__ == "__main__":
    unittest.main()
