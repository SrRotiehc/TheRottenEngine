"""Stella Octangula V2 integration. Run with a virtual display or SDL offscreen."""
import os
import tempfile
from pathlib import Path
import time
import tre as be


def capture(obj):
    obj.render()
    w,h,pixels=be.captureFrame()
    be.flip()
    start=4*((h//2)*w+w//2)
    return tuple(pixels[start:start+3])


def check(folder):
    be.setFPS(0)
    be.setPhysicsAuto(False)
    be.setProfiler(frames=12)
    be.setLighting(False)
    be.warmup(lambda: be.loadHud("square").render(),upscaling=True,rayTracing=True)
    be.setRayTracing(True,backend="gpu",mode="hybrid",reflectivity=0)
    model=be.loadModel("cube",pos=(0,0,-3),transparent=False)
    model.texture(be.createImage(1,1,bytes([255,0,0,255])))
    assert capture(model)==(255,0,0)
    for i in range(25):
        model.color((200-i,255,255))
        assert abs(capture(model)[0]-(200-i))<=1
    stats=be.rayTracingInfo()
    assert stats["materialUpdates"]==25 and stats["geometryBuilds"]==1,stats
    assert stats["geometryUpdates"]==1 and not stats["fallback"]
    model.pos(1,0,-3)
    assert capture(model)==(0,0,0)
    assert be.rayTracingInfo()["refits"]==1
    model.pos(0,0,-3)
    model.texture(be.createImage(1,1,bytes([0,128,0,255])))
    assert capture(model)==(0,128,0)
    model.texture(be.createImage(1,1,bytes((255,0,0,0))))
    model.alphaMode("cutout",.5)
    assert capture(model)==(0,0,0)
    assert not be.rayTracingInfo()["fallback"]
    be.saveImage(str(folder/"red.png"),1,1,bytes((255,0,0,255)))
    plain=be.loadModel("cube",str(folder/"red.png"),pos=(0,0,-3),transparent=False)
    assert capture(plain)==(255,0,0) and not be.rayTracingInfo()["fallback"]
    model.normalMap(be.createImage(1,1,bytes((128,128,255,255))))
    capture(model)
    assert not be.rayTracingInfo()["fallback"] and be.rayTracingInfo()["textureSlots"]==2
    model.billboard(True)
    capture(model)
    assert be.rayTracingInfo()["fallbackIndex"]==0
    for i in range(16):
        plain.render()
    capture(model)
    assert be.rayTracingInfo()["fallbackIndex"]==16
    assert be.profilerReport()["frames"][-1]["windows"][0]["ray"]["fallbackIndex"]==16
    primary=be.currentWindow()
    secondary=be.createWindow(96,64,"Profiler")
    for i in range(16):
        plain.render()
    model.render()
    be.useWindow(secondary)
    plain.render()
    be.flip()
    windows={row["window"]:row for row in be.profilerReport()["frames"][-1]["windows"]}
    assert windows[primary]["ray"]["fallbackIndex"]==16
    assert windows[secondary]["ray"]["fallbackIndex"]==-1
    be.useWindow(primary)
    be.closeWindow(secondary)
    be.setRayTracing(False)
    be.showProfiler(True)
    be.flip()
    be.showProfiler(False)
    path=folder/"profile.json"
    report=be.profilerReport(str(path))
    assert len(report["frames"])==12 and path.exists()
    be.setProfiler(False)
    palette=[be.createImage(2,2,bytes(c)*4) for c in [(255,0,0,255),(0,255,0,255)]]
    for method in ("fast","nearest","adaptive","bilinear"):
        enlarged=be.upscaleTexture(palette[0],128,96,method)
        assert capture(be.loadHud(enlarged))==(255,0,0)
    for t,index in [(0,0),(.5,1),(1,1)]:
        mid=be.interpolateFrames(*palette,t,mode="guarded")
        assert capture(be.loadHud(mid,size=(128,96)))==[(255,0,0),(0,255,0)][index]
    be.setHudBatching(True)
    hud=[be.loadHud(img,size=(10,10)) for img in palette]
    for i in range(10):
        hud[i%2].render()
    be.flip()
    assert be.renderStats()["hudTextureBreaks"]==9
    cleaned=[]
    def arena():
        be.own(object(),lambda:cleaned.append(1))
    be.loadScene("arena",arena)
    for _ in range(100):
        be.changeScene("arena")
    be.unloadScene("arena")
    assert len(cleaned)==101
    be.saveImage(str(folder/"item.png"),2,2,bytes((240,10,15,255))*4)
    job=be.preload(folder,perFrame=1)
    deadline=time.monotonic()+5
    while not job.ready() and time.monotonic()<deadline:
        be.flip()
    assert job.result()["item.png"].size()==(2,2)
    late=be.preload(folder)
    be.changeScene("arena")
    assert late.progress()["cancelled"]
    controls=be.inputMap()
    controls.bind("jump",["space","gamepad_a","touch:0.5,0.5,1,1"])
    controls.save(str(folder/"controls.json"))
    loaded=be.inputMap(str(folder/"controls.json"))
    assert loaded._contexts==controls._contexts
    assert not loaded.down("missing")
    if os.environ.get("SDL_VIDEODRIVER")!="offscreen":
        be.setFrameInterpolation(True,mode="guarded")
        be.setUpscaling("fast")
        be.flip()
        be.flip()
        assert be.renderStats()["interpolatedFrames"]==1
        be.camera.yaw(120)
        be.flip()
        assert be.renderStats()["historyResets"]==1
        be.setFrameInterpolation(False)
    # One field for both features. The real history is local to each window.
    def present(intermediate, temporal, passes, resets=0):
        plain.render()
        be.flip()
        stats=be.renderStats()
        observed=tuple(stats[k] for k in ("interpolatedFrames","temporalFrames","motionPasses","historyResets"))
        assert observed==(intermediate,temporal,passes,resets),observed
    be.setResolution(64,48)
    be.setUpscaling("temporal")
    present(0,0,0,1)
    present(0,1,1)
    be.setFrameInterpolation(True,mode="flow")
    present(0,0,0,1)
    be.setUpscaling("temporal")
    be.setFrameInterpolation(True,mode="flow")
    present(1,1,1)
    be.camera.zoom(1.5)
    present(0,0,0,1)
    present(1,1,1)
    be.setUpscaling("temporal",cut=True)
    present(0,0,0,1)
    present(1,1,1)
    be.setResolution(53,37)
    present(0,0,0,1)
    present(1,1,1)
    other=be.createWindow(80,64,"Independent temporal history")
    be.useWindow(other)
    be.setResolution(40,32)
    be.setUpscaling("temporal")
    present(0,0,0,1)
    present(0,1,1)
    be.useWindow(primary)
    be.closeWindow(other)
    present(1,1,1)
    be.setResolution()
    present(0,0,0,1)
    present(1,0,1)
    be.setFrameInterpolation(False)
    be.setUpscaling()
    present(0,0,0)


if __name__=="__main__":
    be.start(128,96,"Stella Octangula V2")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            check(Path(tmp))
    finally:
        be.quit()
    import mesh_collision
    mesh_collision.check()
    print("HANA_V2_OK")
