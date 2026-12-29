"""Matched 1024-instance unlit raster workload. VSync off; frame intervals."""
from pathlib import Path
import json, math, statistics, sys, time
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/"Compilations"))
import tre as be
W,H=640,360
be.start(W,H)
be.setFPS(0)
be.setLighting(False)
be.windowColor((0,0,0))
be.camera.fov(60)
cube=be.loadModel("cube",scale=.13,color=(0,255,0),lit=False,castShadow=False,receiveShadow=False)
positions=[((i%32)*.18,(i//32)*.18,0.) for i in range(1024)]
batch=cube.staticInstances(positions,cellSize=1000.)
samples=[]
def draw(frame):
    be.camera.pos(2.79+math.sin(frame*.017)*.6,2.79,6)
    batch.render()
try:
    for f in range(151):
        start=time.perf_counter_ns()
        draw(f)
        be.flip()
        elapsed=(time.perf_counter_ns()-start)/1e6
        if f>=31:samples.append(elapsed)
    draw(151)
    w,h,rgba=be.captureFrame()
    assert (w,h)==(W,H),(w,h)
    green=sum(g>180 and r<30 and b<30 for r,g,b in zip(rgba[0::4],rgba[1::4],rgba[2::4]))
    assert green>200,green
    print("TRE_DRAW_COMPARE "+json.dumps(dict(engine="TRE "+be.__version__,renderer=be.gpuName(),
      resolution=[W,H],instances=len(positions),green_pixels=green,metric="wall time per frame, VSync off, no explicit GPU wait",
      median_ms=statistics.median(samples),p95_ms=sorted(samples)[113],samples_ms=samples)))
finally:
    be.quit()
