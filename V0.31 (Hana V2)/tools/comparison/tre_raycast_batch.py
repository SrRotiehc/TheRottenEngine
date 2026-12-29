"""Matched single/batch public API timing; includes Python/native conversions."""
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
            m.addPhysics("static",collider="box",size=(1,1,1))
            objects.append(m)
        rays=[((2*(i%32)+(i%2),5,2*((i//32)%32)),(0,-1,0),10) for i in range(512)]
        functions={"individual":lambda:[be.raycast(*r) for r in rays],
                   "batch":lambda:be.raycastBatch(rays)}
        samples={k:[] for k in functions}
        for block in range(23):
            outputs={}
            for key in (("batch","individual") if block%2 else ("individual","batch")):
                begin=time.perf_counter_ns()
                output=functions[key]()
                elapsed=(time.perf_counter_ns()-begin)/1e6
                hits=[r for r in output if r is not None]
                assert len(hits)==256 and all(r[1]==4.5 for r in hits)
                outputs[key]=output
                if block>=3:samples[key].append(elapsed)
            assert outputs["individual"]==outputs["batch"]
        print("TRE_RAY_BATCH_COMPARE "+json.dumps(
            dict(engine="TRE "+be.__version__,renderer=be.gpuName(),runtime=sys.version.split()[0],
                 bodies=1024,rays_per_batch=512,hits=256,
                 modes={k:dict(samples_ms=v,median_ms=statistics.median(v),p95_ms=sorted(v)[18])
                        for k,v in samples.items()})))
    finally:
        be.quit()
if __name__=="__main__":main()
