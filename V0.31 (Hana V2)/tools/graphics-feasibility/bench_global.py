"""Compare rebuilding the Ball snapshot with global RT. Run with TRE on PYTHONPATH."""
import argparse
import math
import statistics
import time

import tre as be


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--width", type=int, default=640)
    p.add_argument("--frames", type=int, default=60)
    p.add_argument("--backend", default="gpu")
    p.add_argument("--manual", action="store_true")
    args = p.parse_args()
    if args.frames < 1 or args.width < 2:
        p.error("Use at least one frame and two pixels")
    be.startOffscreen(args.width, round(args.width * 9 / 16))
    try:
        be.setFPS(0)
        be.camera.pitch(30)
        floor = be.loadModel("plane", scale=5, rotation=(90, 45, 0))
        ball = be.loadModel("sphere", pos=(0, .5, 0), color=(255, 110, 55))
        if not args.manual:
            be.setRayTracing(True, backend=args.backend, reflectivity=.2)
        for test in ("moving", "camera", "still"):
            samples = []
            for i in range(-8, args.frames):
                x = 0 if test == "still" else math.sin(i * .1)
                ball.pos(x if test == "moving" else 0, .5, 0)
                be.camera.pos(x, 5.5, 8)
                start = time.perf_counter()
                if args.manual:
                    scene = be.createRayScene([floor, ball], [.2, .2])
                    scene.renderTexture(present=True, backend=args.backend)
                else:
                    floor.render()
                    ball.render()
                # Include synchronization and the same readback for both paths.
                be.captureFrame()
                be.flip()
                if i >= 0:
                    samples.append(1000 * (time.perf_counter() - start))
            print(test, "median ms", round(statistics.median(samples), 3),
                  "p95 ms", round(sorted(samples)[math.ceil(.95 * len(samples)) - 1], 3))
        print(scene.device if args.manual else be.rayTracingInfo())
    finally:
        be.quit()


if __name__ == "__main__":
    main()
