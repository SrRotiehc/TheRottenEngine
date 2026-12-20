"""Compare CPU submission and physics costs on the same PC with the same interpreter."""
import ctypes
import json
import math
import tempfile
from pathlib import Path
import statistics
import sys
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]) if len(sys.argv) > 1 else root / "Compilations"))
import tre as be

# GetThreadTimes has coarse resolution on Windows. Label wall measurements explicitly.
timer = time.perf_counter_ns if sys.platform == "win32" else time.thread_time_ns


def measure(name, work, finish=None, clock=timer):
    samples = []
    for n in range(65):
        start = clock()
        work()
        elapsed = clock() - start
        if finish:
            finish()
        if n >= 10:
            samples.append(elapsed / 1e6)
    report[name] = dict(clock=clock.__name__, median_ms=round(statistics.median(samples), 5),
                        p95_ms=round(sorted(samples)[52], 5))

be.start(96, 64)
be.setFPS(0)
be.setPhysicsAuto(False)
be.camera.pos(0, 0, 5)
report = dict(tre=be.__version__, python=sys.version.split()[0], renderer=be.gpuName())
cube = be.loadModel("cube", scale=.04, rotation=(10, 20, 30))
grid = [((i%80-40)*.06, (i//80-25)*.06, 0.) for i in range(4000)]
outside = [(x+200, y, z) for x,y,z in grid]
rot = [(i%360, 25, 13) for i in range(len(grid))]
measure("visible_4000", lambda: cube.renderInstances(grid), be.flip)
measure("culled_4000", lambda: cube.renderInstances(outside), be.flip)
measure("rotations_4000", lambda: cube.renderInstances(grid, rot), be.flip)
def draw():
    for _ in range(1000):
        cube.render()
measure("render_1000", draw, be.flip)
walls = [be.loadModel("cube", pos=(i*2, -3, 0)) for i in range(1000)]
for wall in walls:
    wall.addPhysics("static")
measure("static_1000", lambda: be.stepPhysics(1/60))
cube.addPhysics(gravity=False)
measure("mixed_1001", lambda: be.stepPhysics(1/60))
if hasattr(be, "stepPhysics2D"):
    be.setPhysicsAuto2D(False)
    tiles = [be.loadHud("square", pos=(i*4,40), size=(2,2)) for i in range(1000)]
    for tile in tiles:
        tile.addPhysics("static")
    measure("hud_static_1000", lambda: be.stepPhysics2D(1/60))
    ball = be.loadHud("circle", pos=(0,0), size=(2,2))
    ball.addPhysics(gravity=False)
    measure("hud_mixed_1001", lambda: be.stepPhysics2D(1/60))
# Include presentation and wait for the GPU only in this latency test.
# The engine itself never calls glFinish as part of its frame loop.
gl = ctypes.CDLL("opengl32.dll" if sys.platform == "win32" else "libGL.so.1")
gl.glFinish.restype = None
with tempfile.TemporaryDirectory() as folder:
    config = Path(folder) / "benchmark.txt"
    config.write_text("shadow_size=512\n")
    be.loadLighting(str(config))
be.setResolution(288, 180)
actor = be.loadModel(str(root / "Scout.gltf"))
actor.playAnimation("Wave")
actor.animationAuto(False)
floor = be.loadModel("cube", scale=(16, .1, 16), pos=(0, -.2, 0))
frames = iter(range(65))


def animated_frame():
    i = next(frames)
    be.camera.pos(math.sin(i / 40), 1.4, 6)
    actor.animationTime(actor.animationLength() * (i % 60) / 60)
    actor.pos(math.sin(i / 14), 0, 0)
    floor.render()
    actor.render()
    cube.renderInstances(grid)
    be.flip()
    gl.glFinish()


measure("animated_frame_4000", animated_frame, clock=time.perf_counter_ns)
be.quit()
print(json.dumps(report, indent=2))
