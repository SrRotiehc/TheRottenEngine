"""Wind is opt-in, deterministic, and uses distinct 2D/3D units."""
import math
from pathlib import Path
import sys

def verify(e, call):
    call(e.setFPS, 0)
    call(e.start, 96, 64)
    def close(a,b):
        assert abs(a-b)<1e-5,(a,b)
    try:
        call(e.setPhysicsAuto,False)
        call(e.setPhysicsAuto2D,False)
        assert call(e.getWind)==(0,0,0)
        assert call(e.getWind2D)==(0,0)
        call(e.setWind,(10,0,0))
        call(e.setWind2D,(20,0))
        assert call(e.getWind)==(10,0,0)
        assert call(e.getWind2D)==(20,0)
        m=call(e.loadModel,"sphere",pos=(0,0,0))
        h=call(e.loadHud,"circle",pos=(10,10),size=(10,10))
        for obj in (m,h):
            call(obj.addPhysics,gravity=False,sensor=True)
            assert call(obj.airDrag)==0
            call(obj.airDrag,2)
            assert call(obj.airDrag)==2
            for bad in (-1,math.nan,math.inf,1e7):
                try: obj.airDrag(bad)
                except ValueError: pass
                else: raise AssertionError(bad)
        av=1-math.exp(-2)
        for fps in (30,144):
            m.pos(0,0,0);m.velocity(0,0,0)
            h.pos(10,10);h.velocity(0,0)
            for _ in range(fps):
                e.stepPhysics(1/fps);e.stepPhysics2D(1/fps)
            close(m.pos()[0],10*(1-av/2))
            close(m.velocity()[0],10*av)
            close(h.pos()[0],10+20*(1-av/2))
            close(h.velocity()[0],20*av)
        fire=call(e.createParticles,"square",4,"3D",.4)
        assert call(fire.airDrag)==0
        call(fire.airDrag,2)
        assert call(fire.airDrag)==2
        fire.render()
        e.flip()
    finally:
        call(e.quit)
    assert e.getWind()==(0,0,0)
    assert e.getWind2D()==(0,0)

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre as e
    verify(e,lambda f,*a,**kw:f(*a,**kw))
    print("WIND_OK")
