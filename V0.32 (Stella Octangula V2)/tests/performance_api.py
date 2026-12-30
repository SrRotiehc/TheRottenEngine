"""End-to-end performance features, including retained frames and scene lifetime."""
from pathlib import Path
import struct
import tempfile


def cache_cycle(b):
    with tempfile.TemporaryDirectory() as directory:
        paths = []
        for i in range(129):
            path = Path(directory)/f"{i}.tga"
            path.write_bytes(struct.pack("<BBB9xHHBB",0,0,2,2,2,24,32)+bytes((0,0,i))*4)
            paths.append(str(path))
        for path in paths:
            b.loadTexture(path)
        before = b.cacheStats()
        for path in paths:
            b.loadTexture(path)
        after = b.cacheStats()
        assert after["hits"] - before["hits"] == 129 and after["misses"] == before["misses"]
        b.clearCache()
        b.setTextureCache(1,1,entries=2)
        for i in [0,1,0,2]:
            b.loadTexture(paths[i])
        before = b.cacheStats()
        b.loadTexture(paths[0])
        assert b.cacheStats()["misses"] == before["misses"]
        b.loadTexture(paths[1])
        assert b.cacheStats()["misses"] > before["misses"]
    b.clearCache()
    b.setTextureCache(64)


def verify(b,call=lambda f,*a,**kw:f(*a,**kw)):
    b.start(160,120)
    try:
        b.setFPS(0)
        b.camera.pos(0,0,0)
        # Reflection tests leave the camera rolled across window lifetimes.
        b.camera.rotate(0,0,free=False)
        b.camera.fov(60)
        b.camera.yaw(0)
        b.camera.pitch(0)
        b.lighting.ambient(0)
        b.lighting.indirect(0)
        b.lighting.intensity(0)
        b.lighting.specular(0)
        b.clearCache()
        call(b.setTextureCache,64,64)
        cache_cycle(b)
        call(b.setMeshCache,64,32,entries=2)
        ball=b.loadSphere(segments=24)
        same=b.loadSphere(segments=24)
        size=b.cacheStats()["sphereVRAM"]
        assert size>0 and b.cacheStats()["hits"]>=1
        ball.reshapeSphere(radius=1)
        ball.reshapeSphere(radius=2)
        assert b.cacheStats()["evictions"]==1
        assert same.pos()==(0,0,0)
        b.setMeshCache(64)
        call(b.setLightLimit,32)
        call(b.setLightCulling,True)
        wall=b.loadModel("plane",pos=(0,0,-4),scale=8)
        key=b.loadModel("cube",pos=(0,0,-2))
        key.light((255,0,0),radius=4)
        lamps=[b.loadModel("cube",pos=(0,0,1)) for i in range(32)]
        for m in lamps:m.light(radius=.25)
        def center():
            w,h,p=b.captureFrame()
            i=(w*(h//2)+w//2)*4
            return tuple(p[i:i+3])
        wall.render()
        assert center()[0]>100
        b.flip()
        stats=b.renderStats()
        assert stats["objectLights"]==1 and stats["culledLights"]==32,stats
        # Put the visible key in the high half of the tile mask.
        key.removeLight()
        for m in lamps[:-1]:
            m.pos(2,0,-4)
        key.light((255,0,0),radius=4)
        wall.render()
        assert center()[0]>100
        b.flip()
        assert b.renderStats()["objectLights"]==32
        b.setLightLimit(16)
        call(b.setRayTracingThreads,4)
        scene=call(b.createRayScene,[wall])
        rgba=call(scene.render,96,96)
        b.setRayTracingThreads(1)
        assert rgba==b.raytraceImage([wall],96,96)
        output=call(scene.renderTexture,64,64)
        assert output.size()==(64,64)
        marker=b.loadModel("plane",pos=(0,1,-4),lit=False,color=(255,190,0))
        portrait=b.createRayScene([marker])
        tex=portrait.renderTexture(160,120)
        reference=b.raytraceImage([marker],160,120,backend="gpu")
        b.windowColor((0,0,0))
        b.loadHud(tex,pos=(0,0),size=(160,120),smooth=False).render()
        actual=b.captureFrame()[2]
        top=(34*160+80)*4
        bottom=(86*160+80)*4
        assert actual[top]==reference[2][top]==255 and actual[bottom]==reference[2][bottom]==0
        b.flip()
        wall.pos(40,0,-4)
        assert scene.render(96,96)==rgba
        # The snapshot keeps the old wall position but follows live lamps.
        # Sun, ambient and specular were disabled above. Only the key lights it.
        key.light((0,255,0))
        scene.renderTexture(64,64,present=True)
        current=center()
        assert current[1]>100 and max(current[0],current[2])<3,current
        b.flip()
        other=b.createRayScene([wall])
        other.renderTexture(64,64)
        b.loadHud(output,pos=(0,0),size=(160,120)).render()
        retained=center()
        assert retained[0]>100 and max(retained[1:])<3,retained
        b.flip()
        assert all(k in b.renderStats() for k in
                   ("upscaleMs","lightingMs","rayTracingMs","networkMs","cacheEvictions"))
        call(b.setDynamicResolution,True,targetFPS=144,minScale=.5,maxScale=.5)
        assert b.resolution()==(80,60),b.resolution()
        call(b.setFrameInterpolation,True)
        for _ in range(2):
            b.loadHud("square").render()
            b.flip()
        assert b.renderStats()["interpolatedFrames"]==1
        b.setFrameInterpolation(False)
        b.setDynamicResolution(False)
        assert b.resolution()==(160,120)
    finally:
        b.quit()
    b.start(96,64)
    try:
        try:scene.render(16,16)
        except RuntimeError:pass
        else:raise AssertionError("expired ray scene")
    finally:b.quit()
