"""The same 120 physics inputs must cover three units at any presentation rate."""
import math
from pathlib import Path
import tempfile
import time

import tre as be


def verify(folder, fps, generate):
    be.start(128, 96)
    try:
        be.setFPS(fps)
        if generate:
            be.setFrameInterpolation(True, mode="hybrid", multiplier=2)
        body = be.loadModel("cube", pos=(0,0,-5))
        body.addPhysics("dynamic", gravity=False)
        state = dict(body=body, ticks=0)
        be.loadScripts(folder, "motion", shared=state)
        deadline = time.monotonic()+10
        frames = 0
        while state["ticks"] < 120:
            assert time.monotonic()<deadline
            body.render()
            be.flip()
            frames += 1
        assert math.isclose(body.pos()[0], 3., abs_tol=1e-5), (fps, frames, body.pos())
        print("FIXED_STEP_OK", fps, generate, frames, body.pos()[0])
    finally:
        be.quit()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        Path(folder,"motion.py").write_text("""
def fixed_update(game, dt):
    state = game.shared
    if state["ticks"] < 120:
        state["body"].velocity(3,0,0)
        state["ticks"] += 1
    else:
        state["body"].velocity(0,0,0)
""", encoding="utf-8")
        for limit in (30,60,144,200):
            verify(folder, limit, False)
        verify(folder, 72, True)
