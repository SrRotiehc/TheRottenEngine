"""Compare CPU submission costs for the two demo workloads on one machine."""
from pathlib import Path
import ctypes
import math
import random
import statistics
import sys
import time

root = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"Compilations"))
import tre as be


def benchmark(label, submit):
    samples, frames = [], []
    finish = ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1").glFinish
    for frame in range(70):
        start = time.perf_counter_ns()
        then = time.thread_time_ns()
        submit()
        elapsed = (time.thread_time_ns()-then)/1e6
        be.flip()
        # Wait only in this benchmark to include deferred rendering.
        finish()
        total = (time.perf_counter_ns()-start)/1e6
        if frame>=10:
            samples.append(elapsed)
            frames.append(total)
    stats = be.renderStats()
    print(label, "submission median ms", round(statistics.median(samples),4),
          "submission p95 ms", round(sorted(samples)[56],4),
          "frame median ms", round(statistics.median(frames),4),
          "frame p95 ms", round(sorted(frames)[56],4),
          "draw calls", stats["drawCalls"], "static uploads", stats["staticUploads"])


random.seed(72)
be.start(320,180)
be.setFPS(0)
be.camera.pos(0,0,0)
print(be.gpuName())
try:
    batches = []
    for n,y in [(900,-.75),(180,-.4)]:
        model = be.loadModel("plane",scale=.4)
        model.alphaMode("cutout")
        positions = [(random.randint(-25,25),y,random.randint(-87,87)) for _ in range(n)]
        rotations = [(0,random.randrange(360),0) for _ in positions]
        batches.append((model,positions,rotations))
    static = [m.staticInstances(p,r,cellSize=16) for m,p,r in batches]

    def dynamic_scene():
        for m,p,r in batches:
            m.renderInstances(p,r)

    def static_scene():
        for cells in static:
            cells.render()

    benchmark("1080 dynamic",dynamic_scene)
    benchmark("1080 static",static_scene)
    assert be.renderStats()["staticUploads"]==0
    points = [(random.random()*320,random.random()*180) for _ in range(312)]
    hud = be.loadHud("square",size=(5,5))

    def update_stars():
        c,s = math.cos(.01),math.sin(.01)
        for i,(x,y) in enumerate(points):
            x,y = x-160,y-90
            points[i]=((160+x*c-y*s+1)%320,(90+x*s+y*c+.5)%180)
        hud.renderInstances(points)

    stars = be.createParticles(count=312,size=(5,5))
    stars.wrap()
    stars.angularVelocity(math.degrees(.01)*60)
    stars.velocity(60,30)
    benchmark("312 Python stars",update_stars)
    benchmark("312 native stars",stars.render)
finally:
    be.quit()
