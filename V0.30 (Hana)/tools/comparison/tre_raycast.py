"""Matched public-API ray-query benchmark; no drawing or physics step in timing."""
from pathlib import Path
import json
import statistics
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"Compilations"))
import tre as be

def main():
    be.start(96,64)
    be.setPhysicsAuto(False)
    be.setFPS(0)
    try:
        objects=[]
        for i in range(1024):
            m=be.loadModel("cube",pos=(2*(i%32),0,2*(i//32)),lit=False)
            m.addPhysics(body="static",collider="box",size=(1,1,1))
            objects.append(m)
        origins=[(2*(i%32)+(i%2),5,2*((i//32)%32)) for i in range(512)]
        samples=[]
        for block in range(23):
            hits=0
            worst=0.0
            begin=time.perf_counter_ns()
            for o in origins:
                result=be.raycast(o,(0,-1,0),10)
                if result is not None:
                    hits+=1
                    worst=max(worst,abs(result[1]-4.5))
            elapsed=(time.perf_counter_ns()-begin)/1e6
            assert hits==256 and worst<1e-5,(hits,worst)
            if block>=3:samples.append(elapsed)
        print("TRE_COMPARE "+json.dumps(dict(engine="TRE "+be.__version__,backend="TRE native 3D physics",
            runtime=sys.version.split()[0],renderer=be.gpuName(),bodies=1024,rays_per_batch=512,
            hits=hits,samples_ms=samples,median_ms=statistics.median(samples),
            p95_ms=sorted(samples)[18])))
    finally:
        be.quit()
if __name__=="__main__":main()
