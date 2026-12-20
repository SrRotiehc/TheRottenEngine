"""Compare CPU submission and physics costs on the same PC with the same interpreter."""
import json
from pathlib import Path
import statistics
import sys
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]) if len(sys.argv) > 1 else root / "Compilations"))
import tre as be

def measure(name, work, finish=None):
    samples = []
    for n in range(65):
        start = time.thread_time_ns()
        work()
        elapsed = time.thread_time_ns() - start
        if finish:
            finish()
        if n >= 10:
            samples.append(elapsed / 1e6)
    report[name] = dict(median_ms=round(statistics.median(samples), 5),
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
be.quit()
print(json.dumps(report, indent=2))
