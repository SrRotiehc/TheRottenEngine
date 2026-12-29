"""Measure simulation throughput and SDL swap cadence, including dropped slots."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be


def distribution(values):
    if not values:
        return {}
    values = sorted(values)
    return {f"p{p}":round(values[round(p/100*(len(values)-1))],3) for p in (10,50,90,99)}


def measure(mode, multiplier, cap, frames, objects):
    be.setFPS(0)
    on = mode != "off"
    be.setFrameInterpolation(on, mode=mode if on else "blend", multiplier=multiplier, cut=True)
    intervals, costs, sim, pacing, swaps = [], [], [], [], []
    added = skipped = 0
    for i in range(-6, frames):
        if i == 0:
            be.setFPS(cap)
            start = time.perf_counter()
        begin = time.perf_counter()
        for j, obj in enumerate(objects):
            obj.pos(math.sin(i*.12+j*math.pi)*1.7,j*.65-.35,-4)
            obj.render()
        be.flip()
        if i < 0:
            continue
        sim.append((time.perf_counter()-begin)*1000)
        stats = be.renderStats()
        added += stats["interpolatedFrames"]
        skipped += stats["skippedFrames"]
        intervals.extend(stats["presentIntervalsMs"])
        costs.append(stats["frameGenMs"])
        pacing.append(stats["framePacingMs"])
        swaps.append(stats["intermediateSwapMs"])
    elapsed = time.perf_counter()-start
    return dict(realFPS=round(frames/elapsed,2), presentFPS=round((frames+added)/elapsed,2),
                realFrames=frames, generated=added, skipped=skipped, simulationIntervalMs=distribution(sim),
                swapIntervalMs=distribution(intervals), frameGenSubmitMs=distribution(costs),
                intentionalWaitMs=distribution(pacing), intermediateSwapMs=distribution(swaps))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--size", type=int, nargs=2, default=(1280,720), metavar=("WIDTH","HEIGHT"))
    p.add_argument("--fps", type=int, default=60, help="Real frames/s. Use 0 for uncapped.")
    p.add_argument("--multiplier", type=int, choices=(2,3,4), default=2)
    p.add_argument("--frames", type=int, default=180)
    p.add_argument("--output", type=Path)
    p.add_argument("--gpu", choices=("discrete","integrated"))
    args = p.parse_args()
    if args.fps < 0 or args.frames < 1:
        p.error("Expected fps >= 0 and frames >= 1")
    if args.gpu:
        be.setGPU(args.gpu)
    size = (256,144) if args.quick else args.size
    frames = 24 if args.quick else args.frames
    be.start(*size, "TRE presentation timing")
    try:
        objects = [be.loadModel("cube", color=rgb) for rgb in ((245,80,40),(20,140,255))]
        report = dict(gpu=be.gpuName(), engine=be.__version__, size=be.resolution(),
                      fpsCap=args.fps, multiplier=args.multiplier,
                      units="SDL swap returns, not physical scanout. CPU submission time excludes swaps and waits.",
                      modes={})
        for mode in ("off","blend","guarded","flow","pyramid"):
            report["modes"][mode] = measure(mode,args.multiplier,args.fps,frames,objects)
    finally:
        be.quit()
    data = json.dumps(report,indent=2)
    if args.output:
        args.output.write_text(data+"\n",encoding="utf-8")
    print(data)


if __name__ == "__main__":
    main()
