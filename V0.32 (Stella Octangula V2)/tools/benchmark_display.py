"""Compare explicit GPU paths. Time real presentation and check transfer parity separately."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import platform
from time import perf_counter_ns
import tre as be


def summarize(series):
    result = {}
    for key in series[0]:
        ordered=sorted(s[key] for s in series)
        result[key]={"p50":ordered[(len(ordered)-1)//2],"p95":ordered[math.ceil(.95*len(ordered))-1]}
    return result


def transfer(scene,backend,width,height,frames):
    output={}
    first=None
    for path in ("direct","pbo"):
        be.setResolution(width,height)
        be.setRayTracing(True,backend=backend,transfer=path,reflectivity=0)
        samples=[]
        digest=sha256()
        for n in range(-5,frames):
            scene.color((235,40 if n%2 else 160,60))
            start=perf_counter_ns()
            scene.render()
            be.flip()
            elapsed=(perf_counter_ns()-start)/1e6
            info=be.rayTracingInfo()
            if info["fallback"] or info["transferBytes"]!=width*height*4:
                raise RuntimeError(f"Vulkan host transfer not active {info}")
            if n>=0:
                samples.append(dict(frameMs=elapsed,**{k:info[k] for k in ("waitMs","readbackMs","uploadMs")}))
        for green in (50,200,30):
            scene.color((235,green,60))
            scene.render()
            w,h,data=be.captureFrame()
            be.flip()
            assert (w,h)==(width,height)
            center=4*((h//2)*w+w//2)
            assert abs(data[center+1]-green)<=1
            digest.update(data)
        if first is not None and first!=digest.digest():
            raise AssertionError("direct and pbo images differ")
        first=digest.digest()
        output[path]=dict(stats=summarize(samples),device=info["device"],sha256=digest.hexdigest())
        be.setRayTracing(False)
    return output


def display(scene,width,height,frames,temporal=False):
    output={}
    be.setResolution(width,height)
    legacy=be.__version__=="0.30"
    filters=("bilinear","adaptive") if legacy else ("bilinear","nearest","fast","adaptive")
    modes=("off","blend") if legacy else ("off","blend","guarded")
    if temporal:
        filters=("bilinear","adaptive","temporal")
        modes=("off","guarded","flow")
    for up in filters:
        be.setUpscaling(up)
        for mode in modes:
            if legacy:
                be.setFrameInterpolation(mode!="off",cut=True)
            else:
                be.setFrameInterpolation(mode!="off",mode="blend" if mode=="off" else mode,cut=True)
            samples=[]
            extra=fields=resolved=0
            for n in range(-5,frames):
                scene.pos(math.sin(n*.05),0,-3)
                start=perf_counter_ns()
                scene.render()
                be.flip()
                elapsed=(perf_counter_ns()-start)/1e6
                stats=be.renderStats()
                if n>=0:
                    samples.append(dict(frameMs=elapsed,presentationMs=stats["upscaleMs"],intermediateSwapMs=stats.get("intermediateSwapMs",0.)))
                    extra+=stats["interpolatedFrames"]
                    fields+=stats.get("motionPasses",0)
                    resolved+=stats.get("temporalFrames",0)
            assert extra==(0 if mode=="off" else frames)
            if temporal:
                assert fields==(frames if mode=="flow" or up=="temporal" else 0)
                assert resolved==(frames if up=="temporal" else 0)
            output[up+"_"+mode]=dict(simulations=frames,presents=frames+extra,
                                     motionPasses=fields,temporalFrames=resolved,stats=summarize(samples))
        be.setFrameInterpolation(False)
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--transfer",choices=("vulkan","rtx"))
    p.add_argument("--temporal",action="store_true",help="Compare spatial and temporal modes with local flow")
    p.add_argument("--quick",action="store_true",help="Small CI render targets only")
    p.add_argument("--output",type=Path,default=Path("display.json"))
    args=p.parse_args()
    sizes=((160,90),(256,144)) if args.quick else ((1280,720),(1920,1080))
    frames=5 if args.quick else 60
    be.start(*sizes[-1],"Stella Octangula V2 display benchmark")
    try:
        be.setLighting(False)
        be.setFPS(0)
        scene=be.loadModel("cube",pos=(0,0,-3),color=(235,50,60))
        report=dict(gpu=be.gpuName(),engine=be.__version__,system=platform.platform(),
                    commit=os.getenv("GITHUB_SHA"),window=be.resolution())
        if args.transfer:
            if be.__version__=="0.30":
                p.error("The transfer comparison needs the V0.32 module")
            for width,height in sizes:
                report[f"transfer{height}"]=transfer(scene,args.transfer,width,height,frames)
        report["display"]=display(scene,*sizes[0],frames,args.temporal)
        args.output.write_text(json.dumps(report,indent=2)+"\n")
        print("TRE_DISPLAY_OK",report["gpu"],sizes)
    finally:
        be.quit()


if __name__=="__main__":
    main()
