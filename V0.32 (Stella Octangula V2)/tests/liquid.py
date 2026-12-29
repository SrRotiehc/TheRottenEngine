"""Integration: deterministic height field and actual updated GPU surface."""
from pathlib import Path
import math
import sys

def fail(kind, f, *args, **kwargs):
    try:f(*args,**kwargs)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def verify(e,call):
    e.start(128,96)
    try:
        e.setResolution(128,96)
        e.setFPS(0)
        e.setLighting(False)
        e.windowColor((0,0,0))
        e.camera.pos(0,0,5)
        e.camera.yaw(0)
        e.camera.pitch(0)
        water=call(e.createLiquidSurface,size=(4,4),grid=(33,33),waveSpeed=2,
                   damping=1,maxHeight=1,color=(0,180,255),lit=False,opacity=1)
        assert call(water.height,0,0)==0
        assert call(water.height,2.01,0) is None
        assert call(water.energy)==0
        call(water.render)
        flat=e.captureFrame()
        e.flip()
        call(water.splash,0,0,8,.6)
        call(water.step,.15)
        assert 0<water.height(0,0)<=1
        assert water.height(.25,0)>0
        assert water.height(2,0)==0
        assert water.energy()>0
        call(water.render)
        changed=e.captureFrame()
        assert changed!=flat
        # At the water's base elevation the flat grid is edge-on. A displaced
        # wave actually projects above it, not simply changing a height value.
        w,h,rgba=changed
        nonblack=lambda p:sum(any(p[i:i+3]) for i in range(0,len(p),4))
        assert nonblack(rgba)>nonblack(flat[2])+15
        e.flip()
        water.render()
        assert e.captureFrame()==changed
        e.flip()
        call(water.reset)
        assert water.energy()==0 and water.height(0,0)==0
        water.render()
        assert e.captureFrame()==flat
        e.flip()

        a=e.createLiquidSurface(size=(8,8),grid=(33,33),pos=(10,3,-20),damping=2)
        b=e.createLiquidSurface(size=(8,8),grid=(33,33),pos=(10,3,-20),damping=2)
        for obj,fps in ((a,30),(b,144)):
            obj.splash(10,-20,2,.6)
            for _ in range(fps):obj.step(1/fps)
            assert obj.height(14,-20)==3
            assert obj.height(14.01,-20) is None
        for x,z in [(10,-20),(10.25,-20.25),(11,-20),(12,-21)]:
            assert abs(a.height(x,z)-b.height(x,z))<1e-10
        assert abs(a.energy()-b.energy())<1e-10
        a.unload();b.unload()
        fail(ValueError,water.step,math.nan)
        fail(ValueError,water.splash,3,0)
        fail(ValueError,e.createLiquidSurface,size=(.01,.01),grid=(129,129),waveSpeed=1000)
        call(water.unload)
        fail(RuntimeError,water.render)
        call(water.unload)
    finally:
        e.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("LIQUID_OK")
