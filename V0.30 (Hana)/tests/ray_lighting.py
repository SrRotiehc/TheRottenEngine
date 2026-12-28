"""Compare light positions and colors against actual forward-rendered pixels."""
from pathlib import Path
import sys
import tempfile


def verify(b,backend):
    b.startOffscreen(161,121,driver="offscreen" if sys.platform.startswith("linux") else None)
    try:
        b.setFPS(0)
        b.camera.pos(0,0,0)
        b.camera.rotate(0,0,free=False)
        b.camera.yaw(0)
        b.camera.pitch(0)
        b.camera.fov(60)
        b.windowColor((0,0,0))
        wall=b.loadModel("plane",pos=(0,0,-5),scale=7,color=(195,195,195))
        marker=b.loadModel("cube",pos=(0,0,-4))
        scene=b.createRayScene([wall])

        def probe(x=0,models=(wall,),snapshot=scene):
            # Compare a world point, even after moving the camera.
            px,py,_=map(int,b.camera.worldToScreen((x,0,-5)))
            def rgb(frame):
                w,h,buf=frame
                assert 0<=px<w and 0<=py<h
                i=4*(py*w+px)
                return tuple(buf[i:i+3])
            for m in models:
                m.render()
            forward=rgb(b.captureFrame())
            b.flip()
            snapshot.renderTexture(present=True,backend=backend)
            live=rgb(b.captureFrame())
            b.flip()
            cpu=rgb(snapshot.render(*b.resolution()))
            readback=rgb(b.raytraceImage(list(models),*b.resolution(),backend=backend))
            for test in (live,cpu,readback):
                assert max(abs(i-j) for i,j in zip(forward,test))<=3,(x,backend,forward,live,cpu,readback)
            return forward

        with tempfile.TemporaryDirectory() as tmp:
            config=Path(tmp)/"light.txt"
            config.write_text("sun_direction = 0 0 -1\nsun_color = 255 120 60\n"
                              "sun_intensity = 1\nambient = 0\nindirect = 0\nspecular = 0\n"
                              "shadow_strength = 1\nshadow_filter = 0\nshadow_size = 512\n"
                              "shadow_distance = 6\n",encoding="ascii")
            b.loadLighting(str(config))
        assert max(probe())==0
        b.lighting.fromModel(marker,wall)
        r,g,blue=probe()
        assert r>g>blue>0
        # A blocker in front of the wall casts onto opposite sides when
        # the sun moves. The same static snapshot must follow both changes.
        blocker=b.loadModel("plane",pos=(0,0,-4),scale=.6,lit=False)
        both=(wall,blocker)
        blocked=b.createRayScene(list(both))
        for side in (-1,1):
            b.lighting.direction(side,0,1)
            assert max(probe(-side,both,blocked))<4
            assert probe(side,both,blocked)[0]>100
        b.lighting.intensity(0)
        assert max(probe())==0
        marker.light(color=(255,0,0),radius=2.2,offset=(-1.5,0,0))
        assert probe(-1.5)[0]>100 and max(probe(1.5))==0
        marker.rotation(0,180,0)
        assert probe(1.5)[0]>100 and max(probe(-1.5))==0
        marker.rotation(0,0,0)
        marker.light(color=(0,255,0),offset=(0,0,0),angle=24)
        marker.pos(.75,0,-4)
        b.camera.pos(-.625,0,0)
        assert probe(.75)[1]>100 and max(probe(-.75))==0
        marker.rotation(0,180,0)
        assert max(probe(.75))==0
        marker.rotation(0,0,0)
        b.setLightLimit(0)
        assert max(probe(.75))==0
        b.setLightLimit(16)
        marker.light(False)
        assert max(probe(.75))==0
        marker.light(True)
        assert probe(.75)[1]>100
        # Exercise distinct colors on a single surface, a moving view and
        # a rolled camera. The same scene must keep world-space alignment.
        second=b.loadModel("cube",pos=(-.75,0,-4))
        second.light((0,0,255),radius=1.5)
        b.camera.rotate(0,0,27,True)
        assert probe(.75)[1]>100 and probe(-.75)[2]>80
        b.setLightCulling(False)
        assert probe(.75)[1]>100 and probe(-.75)[2]>80
        b.setLightCulling(True)
        b.camera.rotate(0,0,free=False)
        second.unload()
        marker.removeLight()
        assert max(probe(.75))==0
        b.setLighting(False)
        assert min(probe())>190
        print("RAY_LIGHT_SYNC_OK",backend)
    finally:
        b.quit()
