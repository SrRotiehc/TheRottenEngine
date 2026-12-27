"""Two real loopback clients controlled by an authoritative grid server."""
import argparse
import time
from tre_net import Server, Client, RejectInput


def on_join(state, player):
    state["positions"][str(player)] = [0, 0]
    return state


def on_leave(state, player):
    state["positions"].pop(str(player), None)
    return state


def on_input(state, player, payload):
    if set(payload) != {"dx", "dz"}:
        raise RejectInput("expected move axes")
    dx, dz = payload["dx"], payload["dz"]
    if type(dx) is not int or type(dz) is not int or abs(dx) + abs(dz) > 1:
        raise RejectInput("one cardinal step only")
    p = state["positions"][str(player)]
    state["positions"][str(player)] = [max(-16, min(16, p[0] + dx)),
                                     max(-16, min(16, p[1] + dz))]
    return state


def create_server():
    return Server({"positions": {}}, on_input=on_input, on_join=on_join, on_leave=on_leave)


def wait_state(client, predicate, seconds=3):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for event in client.poll():
            if event["type"] == "disconnected":
                raise ConnectionError(event["reason"])
            if event["type"] == "state" and predicate(event):
                return event
        time.sleep(.01)
    raise TimeoutError("snapshot predicate not met")


def demo():
    server = create_server()
    port = server.start()
    try:
        with Client.connect(port) as a, Client.connect(port) as b:
            p = lambda s: s["state"]["positions"] == {str(a.id): [1, 0], str(b.id): [0, -1]}
            a.send_input({"dx": 1, "dz": 0})
            b.send_input({"dx": 0, "dz": -1})
            one, two = wait_state(a, p), wait_state(b, p)
            assert one["state"] == two["state"]
            print("TRE_TWO_CLIENTS_OK", one["state"])
    finally:
        server.close()


def serve(port):
    server = create_server()
    try:
        actual = server.start(port)
        print(f"TRE grid server 127.0.0.1:{actual}", flush=True)
        while server.running:
            for event in server.poll():
                print(event, flush=True)
            time.sleep(.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--server", action="store_true", help="run a separate local server")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    serve(args.port) if args.server else demo()
