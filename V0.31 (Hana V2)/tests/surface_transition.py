"""HUD and 3D plane share a texture, with projection-correct transitions."""
from pathlib import Path
import math
import sys

def close(a,b,tol=.001):
    assert abs(a-b)<tol,(a,b)

def fail(kind, f, *args):
    try:f(*args)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def pixel(frame,x,y):
    w,h,data=frame
    i=(y*w+x)*4
    return tuple(data[i:i+4])

def verify(e,call):
    e.start(128,96)
    try:
        e.setResolution(128,96)
        e.setFPS(0)
        e.setLighting(False)
        e.windowColor((0,0,0))
        tex=e.createImage(2,2,bytes((255,0,0,255))*2+bytes((0,0,255,255))*2)
        s=call(e.createSurfaceTransition,tex,pos=(32,24),size=(64,48),depth=3,smooth=False)
        assert s.texture is tex
        call(s.render,0)
        frame=e.captureFrame()
        assert pixel(frame,50,32)==(255,0,0,255)
        assert pixel(frame,50,64)==(0,0,255,255)
        assert pixel(frame,5,5)==(0,0,0,255)
        e.flip()
        call(s.render,1)
        world=e.captureFrame()
        assert world==frame # exact nearest-neighbor geometry + texture orientation
        e.flip()

        # A real model is occluded by 3D geometry, unlike a HUD representation.
        blocker=e.loadModel("plane",pos=e.camera.screenToWorld((64,48),1.5),
                            color=(0,255,0),scale=(3,3,1),lit=False,transparent=False)
        blocker.render()
        s.render(1)
        assert pixel(e.captureFrame(),50,32)==(0,255,0,255)
        e.flip()
        blocker.render()
        s.render(0)
        assert pixel(e.captureFrame(),50,32)==(255,0,0,255)
        e.flip()

        assert call(s.toHud) is s.hud
        for a,b in zip(s.hud.pos()+s.hud.size(),(32,24,64,48)):close(a,b)

        # Active camera axes, roll, zoom and off-center HUD pivot all participate.
        e.camera.rotate(yaw=34,pitch=22,roll=43,free=True)
        e.camera.zoom(1.4)
        s.hud.pivot((.1,.9))
        s.hud.rotation(30)
        s.hud.pos(18,12)
        assert call(s.toWorld,3) is s.plane
        assert call(s.toHud) is s.hud
        for a,b in zip(s.hud.pos()+s.hud.size(),(18,12,64,48)):close(a,b)
        close(s.hud.rotation(),30)
        # Verify geometry on screen, not merely inverse formulas.
        s.render(0)
        image=e.captureFrame()
        e.flip()
        s.render(1)
        plane=e.captureFrame()
        difference=sum(a!=b for a,b in zip(image[2],plane[2]))
        assert difference<100,difference # raster edge rounding may differ
        e.flip()

        # Intermediate render is ordinary alpha-over; opacity is not mutated.
        s.hud.opacity(.8);s.plane.opacity(.6)
        call(s.render,.5)
        close(s.hud.opacity(),.8);close(s.plane.opacity(),.6)
        e.flip()
        fail(ValueError,s.render,1.1)
        fail(ValueError,s.toWorld,.01)
        s.plane.rotation(0,0,0)
        fail(ValueError,s.toHud)
        s.toWorld(3)

        # Use a complete HUD layout rendered onto a single live texture as a
        # world surface, and observe updates without reloading the plane.
        target=e.createRenderTarget(32,16)
        rect=e.loadHud("square",pos=(0,0),size=(32,16),color=(0,255,0),transparent=False)
        target.capture(rect.render)
        e.camera.rotate(yaw=0,pitch=0,roll=0,free=False)
        # The current camera orientation is not relevant: the surface aligns.
        live=e.createSurfaceTransition(target,pos=(32,24),size=(64,48),depth=3,smooth=False)
        live.render(1)
        assert pixel(e.captureFrame(),64,48)==(0,255,0,255)
        e.flip()
        rect.color((255,255,0))
        target.capture(rect.render)
        live.render(0)
        assert pixel(e.captureFrame(),64,48)==(255,255,0,255)
        e.flip()
    finally:
        e.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("SURFACE_TRANSITION_OK")
