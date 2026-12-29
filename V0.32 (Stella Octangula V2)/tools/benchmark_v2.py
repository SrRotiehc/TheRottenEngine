"""Independent processes and functional checks. No wall-time gate across unlike hosts."""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


def sample(fn, check):
    samples = []
    for index in range(-5, 25):
        start = time.perf_counter_ns()
        out = fn(index)
        ms = (time.perf_counter_ns()-start)/1e6
        check(out, index)
        if index >= 0:
            samples.append(ms)
    ordered = sorted(samples)
    return dict(p50=ordered[12],p95=ordered[math.ceil(.95*len(ordered))-1],samples=samples)


def probes(be, side, moving, rows):
    models = []
    rays = []
    for i in range(side*side):
        obj = be.loadModel("cube",pos=(i%side*2,0,i//side*2))
        obj.addPhysics("kinematic" if i<moving else "static",size=(1,1,1))
        models.append(obj)
    for j in range(512):
        k = ((j//2)*73) % len(models)
        rays.append(((k%side*2+j%2,5,k//side*2),(0,-1,0),10))

    def check(hits,index):
        assert len(hits)==512
        for j,hit in enumerate(hits):
            if j%2:
                assert hit is None
            else:
                raised = moving and index%2 and rays[j][0]==(0,5,0)
                assert hit and abs(hit[1]-(3.5 if raised else 4.5))<.0001

    def batch(index):
        if moving:
            models[0].pos(0,index%2,0)
        return be.raycastBatch(rays)
    if not moving:
        rows["single"] = sample(lambda _: [be.raycast(*r) for r in rays],check)
    rows["mixed" if moving else "batch"] = sample(batch, check)
    for model in models:
        model.unload()


def pixels(be, rows, captures):
    def display(img):
        be.loadHud(img,size=(320,180)).render()
        w,h,frame = be.captureFrame()
        be.flip()
        assert (w,h)==(320,180)
        return frame

    def record(name, frame):
        if captures:
            be.saveImage(str(captures/(name+".png")),320,180,frame)

    def pattern(offset):
        return be.createImage(160,90,b"".join(bytes([255*(x>=y+offset),0,0,255])
                    for y in range(90) for x in range(160)))
    a,b = pattern(10),pattern(50)
    for method in ("nearest","bilinear","fast","adaptive"):
        def check(frame,index):
            assert frame[0]==0 and frame[319*4]==255
            if method=="nearest":
                for y in range(180):
                    i = (320*y+2*(y//2+10))*4
                    assert frame[i-4]==0 and frame[i]==255
            if index==0:
                record(method,frame)
        rows[method] = sample(lambda _: display(be.upscaleTexture(a,320,180,method)),check)
    for mode in ("blend","guarded"):
        def check_mid(frame,index):
            value = frame[4*(90*320+150)]
            assert (120<=value<=135 if mode=="blend" else value==0), (mode,value)
            if index==0:
                record(mode,frame)
        rows[mode] = sample(lambda _: display(be.interpolateFrames(a,b,.5,mode=mode)),check_mid)
    cut = display(be.interpolateFrames(a,b,.25,cut=True,mode="guarded"))
    assert cut==display(b)
    record("cut",cut)
    moved = display(be.interpolateFrames(a,b,.5,motion=(40,0),mode="guarded"))
    assert moved[4*(320*90+140)]==0 and moved[4*(320*90+160)]==255
    record("motion",moved)


def run(captures):
    import tre as be
    be.start(320,180,"Stella Octangula V2 benchmarks")
    try:
        be.setFPS(0)
        be.setPhysicsAuto(False)
        be.setSmoothing(False)
        rows = {}
        probes(be,32,256,rows)
        probes(be,64,0,rows)
        pixels(be,rows,captures)
        return dict(engine=be.__version__,renderer=be.gpuName(),platform=platform.platform(),
                    graphics=be.gpuCapabilities(),cpu=platform.processor(),python=sys.version,
                    commit=os.environ.get("GITHUB_SHA"),metrics=rows)
    finally:
        be.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("report.json"))
    parser.add_argument("--baseline",type=Path)
    parser.add_argument("--captures",type=Path)
    parser.add_argument("--child",action="store_true")
    args = parser.parse_args()
    if args.child:
        if args.captures:
            args.captures.mkdir(parents=True,exist_ok=True)
        print("TRE_DATA="+json.dumps(run(args.captures),default=str))
        return
    runs = []
    for i in range(3):
        cmd = [sys.executable, "-B", __file__, "--child"]
        if i==0 and args.captures:
            cmd += ["--captures",str(args.captures)]
        out = subprocess.check_output(cmd,text=True)
        runs.append(json.loads(out.split("TRE_DATA=")[1].splitlines()[0]))
    report = dict(unit="ms",runs=runs,review=[])
    if args.baseline:
        prior = json.loads(args.baseline.read_text())["runs"]
        if len(prior)!=3 or any(a[k]!=b[k] for a,b in zip(prior,runs)
                               for k in ("renderer","platform","cpu","python")):
            raise ValueError("Use three samples on the same host, renderer and Python")
        for name in runs[0]["metrics"]:
            if sum(a["metrics"][name]["p95"]*1.15 < b["metrics"][name]["p95"]
                   for a,b in zip(prior,runs))>=2:
                report["review"].append(name)
    args.output.write_text(json.dumps(report,indent=2)+"\n")
    for name in runs[0]["metrics"]:
        print(name,"p95 ms",*[round(r["metrics"][name]["p95"],4) for r in runs])
    if report["review"]:
        print("Check regressions on the reference host",report["review"])


if __name__=="__main__":
    main()
