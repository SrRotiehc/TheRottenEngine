"""Optional TRE renderer client: start grid_demo.py --server in another terminal."""
import argparse
import time
import tre as be
from tre_net import Client


def main(port, smoke=False):
    client = Client.connect(port)
    try:
        be.setFPS(60)
        width, height = (128, 96) if smoke else (960, 540)
        be.start(width, height, "TRE Multiplayer", not smoke)
        be.setLighting(False)
        be.windowColor((0, 0, 0))
        player = be.loadModel("cube", "", (0, 0, 0), .65)
        player.color((255, 0, 0))
        be.camera.pos(0, 15, 22)
        be.camera.rotate(0, 35)
        positions = []
        deadline = time.monotonic() + 5
        while be.running() and client.connected:
            for event in client.poll():
                if event["type"] == "state":
                    positions = [(x, 0, z) for x, z in event["state"]["positions"].values()]
            for key, dx, dz in (("w", 0, -1), ("s", 0, 1), ("a", -1, 0), ("d", 1, 0)):
                if be.keyPressed(key):
                    client.send_input({"dx": dx, "dz": dz})
                    break
            if positions:
                player.renderInstances(positions)
            if smoke and len(positions) >= 2:
                w, h, rgba = be.captureFrame()
                red = sum(1 for i in range(0, len(rgba), 4)
                          if rgba[i] > 100 and rgba[i+1] < 40 and rgba[i+2] < 40)
                if red:
                    print("TRE_NETWORK_RENDER_OK", w, h, len(positions), red, flush=True)
                    be.flip()
                    return
            be.flip()
            if smoke and time.monotonic() > deadline:
                raise TimeoutError("network render smoke test timed out")
        if smoke:
            raise RuntimeError("network render smoke test stopped before proof")
    finally:
        client.close()
        be.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--smoke", action="store_true", help="finite renderer integration test")
    args = parser.parse_args()
    main(args.port, args.smoke)
