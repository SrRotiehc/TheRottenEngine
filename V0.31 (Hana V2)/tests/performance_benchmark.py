"""Optional desktop test. Run from the Hana directory after building TRE."""
from pathlib import Path
import ctypes
import math
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
import tre as be


def main():
    # Synchronize only for this benchmark so GPU work is charged to its frame.
    lib = ctypes.WinDLL("opengl32.dll") if sys.platform == "win32" else ctypes.CDLL("libGL.so.1")
    def report(label, action, count=60):
        elapsed = []
        for i in range(count + 12):
            start = time.perf_counter_ns()
            output = action()
            lib.glFinish()
            if i >= 12:
                elapsed.append((time.perf_counter_ns() - start) / 1e6)
            del output
        print(f"{label:30} {statistics.median(elapsed):8.3f} "
              f"{sorted(elapsed)[math.ceil(.95*count)-1]:8.3f}", flush=True)

    be.start(960, 540, "TRE performance checks")
    try:
        be.setFPS(0)
        be.setPhysicsAuto(False)
        be.camera.pos(0, 0, 0)
        be.camera.yaw(0)
        be.camera.pitch(0)
        print(be.gpuName(), sys.version.split()[0])
        print(f"{'Milliseconds':30} {'median':>8} {'p95':>8}")
        cube = be.loadModel("cube",pos=(0,0,-3),scale=2,rotation=(15,35,0))
        sphere = be.loadSphere(pos=(0,0,-3),radius=1)
        fixed = be.createRayScene([sphere])
        be.setRayTracingThreads(1)
        report("CPU sphere fresh",lambda:be.raytraceImage([sphere],192,192),24)
        report("CPU sphere retained",lambda:fixed.render(192,192),24)
        be.setRayTracingThreads(4)
        report("CPU sphere four workers",lambda:fixed.render(192,192),24)
        preview = be.createRayScene([cube])
        report("GPU cube with readback",lambda:be.raytraceImage([cube],192,192,backend="gpu"))
        report("GPU cube retained texture",lambda:preview.renderTexture(192,192))
        be.setResolution(480,270)
        wall = be.loadModel("plane",pos=(0,0,-5),scale=12,castShadow=False,receiveShadow=False)
        key = be.loadModel("cube",pos=(0,0,-3))
        key.light((255,0,0),radius=4)
        lamps = [be.loadModel("cube",pos=(0,0,1+.05*i)) for i in range(15)]
        for lamp in lamps:
            lamp.light(radius=.25)

        def frame():
            wall.render()
            be.flip()

        for active in (False,True):
            be.setLightCulling(active)
            report(f"Cull lights {active}",frame)
            print("Contributing lights",be.renderStats()["objectLights"])
        be.setLighting(False)
        for mode, sharpness in (("bilinear",0),("adaptive",.25),("adaptive",0)):
            be.setUpscaling(mode,sharpness)
            report(f"480x270 to 960x540 {mode} {sharpness}",frame)
    finally:
        be.quit()


if __name__=="__main__":
    main()
