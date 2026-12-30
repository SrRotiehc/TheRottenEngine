"""Headless, self-contained tests. No requests to a real gateway or external host."""
import runpy
import socket
import ssl
import struct
import tempfile
import threading
import time
from pathlib import Path


def wait_for(test, timeout=4):
    deadline = time.monotonic()+timeout
    while time.monotonic()<deadline:
        if test():
            return
        time.sleep(.01)
    raise AssertionError("Timed out waiting for a local networking event")


def verify(be,call):
    certs = Path(__file__).resolve().parents[1]/"tools/examples/multiplayer/dev_certs.py"
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)/"certs"
        runpy.run_path(str(certs))["generate"](root)
        def credentials(name):
            return call(be.mutualTLS,root/(name+".pem"),root/(name+".key"),root/"ca.pem",server=name=="server")
        def move(state,peer,input):
            state["positions"][str(peer)] = input["pos"]
            return state
        server = call(be.startServer,0,tls=credentials("server"),state={"positions":{}},onInput=move)
        try:
            a = call(be.connect,port=server.port,tls=credentials("alice"),serverName="localhost")
            b = call(be.connect,port=server.port,tls=credentials("bob"))
            try:
                assert a.id!=b.id
                assert call(a.send,{"pos":[1,0,0]})==call(b.send,{"pos":[2,0,0]})==1
                def synced():
                    call(a.poll)
                    call(b.poll)
                    return len(call(a.snapshot)["positions"])==len(call(b.snapshot)["positions"])==2 if (
                        "positions" in a.snapshot() and "positions" in b.snapshot()) else False
                wait_for(synced)
                assert call(server.snapshot)==a.snapshot(smooth=False)==b.snapshot(smooth=False)
                assert len(call(server.status)["players"])==2
                assert isinstance(call(server.poll),list)
                try:
                    be.connect(port=server.port,tls=credentials("alice"),serverName="invalid.example")
                except ssl.SSLCertVerificationError:
                    pass
                else:
                    raise AssertionError("Unexpected hostname accepted")
                tls = ssl.create_default_context(cafile=root/"ca.pem")
                tls.verify_flags |= ssl.VERIFY_X509_STRICT
                tls.minimum_version = ssl.TLSVersion.TLSv1_2
                try:
                    be.connect(port=server.port,tls=tls)
                except (ssl.SSLError,ConnectionError,ValueError,EOFError):
                    pass
                else:
                    raise AssertionError("Client without certificate accepted")
                assert len(server.status()["players"])==2
            finally:
                call(a.close)
                call(b.close)
        finally:
            call(server.close)
    for attempt in (lambda:be.startServer(0,nat=True), lambda:be.startServer(0,host="192.0.2.1"),
                    lambda:be.connect("192.0.2.1")):
        try:
            attempt()
        except ValueError:
            continue
        raise AssertionError("Unexpected access without mutual TLS")
    print("STELLA_MTLS_OK two clients, strict hostname and client certificate")
    gateway(be)


def gateway(be):
    # Local emulation of an authorized gateway, including an assigned port
    # different from the internal one and renewal with the assigned port.
    packets = []
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1",0))
        sock.settimeout(5)
        def serve():
            while True:
                packet,source = sock.recvfrom(64)
                op = packet[1]
                reply = struct.pack("!BBHI",0,op+128,0,10)
                if op==0:
                    assert packet==b"\0\0"
                    reply += socket.inet_aton("192.0.2.1")
                else:
                    assert op==2
                    _,local,public,ttl = struct.unpack("!HHHI",packet[2:])
                    packets.append((local,public,ttl))
                    reply += struct.pack("!HHI",local,47111 if ttl else 0,1 if ttl else 0)
                sock.sendto(reply,source)
                if op==2 and not ttl:
                    return
        responder = threading.Thread(target=serve,daemon=True)
        responder.start()
        lease = be._network()._PortMapping("127.0.0.1",7788,"192.168.1.1")
        lease.router = sock.getsockname()
        try:
            lease.start()
            assert lease.endpoint==("192.0.2.1",47111)
            wait_for(lambda:len(packets)>=2)
        finally:
            lease.close()
        responder.join(1)
        assert not responder.is_alive()
        assert packets[:2]==[(7788,0,3600),(7788,47111,3600)] and packets[-1]==(7788,0,0)
        assert lease.endpoint is None and lease.error is None
    print("STELLA_NAT_SIMULATION_OK create, renew, delete")


if __name__=="__main__":
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
