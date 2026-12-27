"""Native deformation changes actual geometry/pixels and updates bounds."""
import math
import sys
from pathlib import Path


def verify(e,call=lambda f,*args,**kwargs:f(*args,**kwargs)):
    def fail(fn,*args,**kwargs):
        try:fn(*args,**kwargs)
        except ValueError as error:
            assert error.tre_code=="TRE-E002",(repr(error),error.tre_code)
            return
        raise AssertionError(fn.__name__)

    def equal(a,b):
        return len(a)==len(b) and all(
            math.isclose(x,y,abs_tol=1e-6) for aa,bb in zip(a,b) for x,y in zip(aa,bb))
    e.start(192,128)
    try:
        e.setFPS(0)
        e.setPhysicsAuto(False)
        e.setLighting(False)
        e.camera.pos(0,0,5)
        e.windowColor((0,0,0))

        model=e.loadModel("plane",color=(255,30,10),lit=False)
        # Indexed strip with enough longitudinal divisions for a real wave.
        positions=[(x,y,0) for x in (-1,-.5,0,.5,1) for y in (-.35,.35)]
        triangles=[face for i in range(4) for face in
                   ((2*i,2*i+2,2*i+1),(2*i+1,2*i+2,2*i+3))]
        uv=[((p[0]+1)/2,(p[1]+.35)/.7) for p in positions]
        model.setMesh(positions,triangles,uv)
        baseline=model.vertices()
        original_triangles=model.triangles()

        def capture(obj):
            obj.render()
            frame=e.captureFrame()
            e.flip()
            assert any(v>128 for v in frame[2][::4])
            return frame[2]

        clone=model.clone()
        before=capture(model)
        call(model.deformWave,1,.5,0,"x")
        wave=model.vertices()
        assert not equal(wave,baseline)
        assert model.triangles()==original_triangles
        after=capture(model)
        assert after!=before and capture(clone)==before
        assert model.color()==(255,30,10) and model.pos()==(0,0,0)
        model.deformWave(1,.5,0,"x")
        assert model.vertices()==wave and capture(model)==after

        call(model.deformTwist,90,"x")
        twist=model.vertices()
        assert not equal(twist,wave)
        for p,q in zip(baseline,twist):
            assert math.isclose(p[0],q[0],abs_tol=1e-6)
            assert math.isclose(math.hypot(*p[1:]),math.hypot(*q[1:]),abs_tol=1e-6)
        call(model.deformBend,30,"x")
        bend=model.vertices()
        assert not equal(bend,twist)
        fail(model.deformBend,10000,"x")
        fail(model.deformWave,float("nan"))
        fail(model.deformWave,1,-1)
        fail(model.deformTwist,1,"bad")
        assert model.vertices()==bend

        call(model.resetDeformation)
        assert equal(model.vertices(),baseline)
        assert capture(model)==before
        # resetDeformation did not erase setMesh; resetMesh still returns the
        # original primitive with its own topology.
        model.resetMesh()
        assert len(model.vertices())==4

        # Automatic sphere bounds/center follow a shifted mesh; explicitly
        # specified size+offset do not change. No triangle collider implied.
        ball=e.loadModel("sphere")
        ball.addPhysics("dynamic","sphere",gravity=False)
        fixed=e.loadModel("sphere")
        fixed.addPhysics("dynamic","sphere",gravity=False,size=(1,1,1),offset=(0,0,0))
        probe=e.loadModel("cube",pos=(0,1,0),scale=.2)
        probe.addPhysics("static","box")
        assert not ball.collidesWith(probe) and not fixed.collidesWith(probe)
        ball.deformWave(1,0,90,"x")
        fixed.deformWave(1,0,90,"x")
        assert ball.collidesWith(probe) and not fixed.collidesWith(probe)
        assert ball.pos()==(0,0,0)
        ball.resetDeformation()
        assert not ball.collidesWith(probe)
        fixed.resetMesh()
        assert not fixed.collidesWith(probe)

        animated=e.loadModel(str(Path(__file__).resolve().parents[1]/"Scout.gltf"))
        fail(animated.deformTwist,30)
    finally:
        e.quit()


if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/"Compilations"))
    import tre
    verify(tre)
    print("DEFORMATION_OK",sys.version.split()[0])
