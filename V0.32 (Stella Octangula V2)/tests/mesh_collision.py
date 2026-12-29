"""Regression tests for explicit 3D surface colliders, run on actual TRE builds."""
from pathlib import Path
import tempfile
import tre as be


def rejects(fn, *args, **kw):
    try:
        fn(*args, **kw)
    except ValueError:
        return
    raise AssertionError("invalid mesh collider accepted")


def platform(model):
    # A single model with a two-unit opening. Opposite windings are deliberate.
    mesh = [(-4,0,-3), (-1,0,-3), (-1,0,3), (-4,0,3),
            (1,0,-3), (4,0,-3), (4,0,3), (1,0,3)]
    model.setMesh(mesh, [(0,1,2), (0,2,3), (4,6,5), (4,7,6)])


def check():
    be.start(160, 90, "TRE triangle colliders")
    try:
        be.setPhysicsAuto(False)
        be.setFPS(0)
        stage = be.loadModel("cube")
        platform(stage)
        rejects(stage.addPhysics, "static", "mesh", size=(1,1,1))
        rejects(stage.addPhysics, "static", "mesh", offset=(1,0,0))
        assert not stage.hasPhysics()
        stage.addPhysics("static", collider="mesh")
        stage.collisionLayer(4)
        down = (0,-1,0)
        def cast(x, z=0):
            return be.raycast((x,3,z),down,10,4)
        assert cast(0) is None
        assert cast(2) == (stage,3.,(2.,0.,0.))
        rays = [((x,3,0),down,10,4) for x in (-2,0,2)]
        assert be.raycastBatch(rays) == [cast(-2), None, cast(2)]
        assert be.raycast((-2,-3,0),(0,1,0),3,4)[1] == 3
        assert be.raycast((-2,3,0),down,2.99,4) is None
        assert be.raycast((0,0,0),(1,0,0),3,4)[1] == 1
        for x in (-2,0,2):
            desired = [stage] if x else []
            assert be.overlapSphere((x,.1,0),.2,4) == desired
            assert be.overlapBox((x,0,0),(.5,.5,.5),4) == desired
            assert be.overlapCone((x,1,0),down,5,2,4) == desired

        for shape in ("sphere","capsule","box","mesh"):
            bodies = []
            for x in (-2,0,2):
                obj = be.loadModel("cube", pos=(x,2,0))
                opts = dict(size=(1,2,1)) if shape=="capsule" else {}
                obj.addPhysics("dynamic", shape, **opts)
                bodies.append(obj)
            be.stepPhysics(1)
            for i,obj in enumerate(bodies):
                if i==1:
                    assert obj.pos()[1] < -2 and not obj.isGrounded(), shape
                    assert not obj.collidesWith(stage)
                else:
                    expected = 1. if shape=="capsule" else .5
                    assert abs(obj.pos()[1]-expected)<1e-5, (shape,obj.pos())
                    assert obj.isGrounded() and obj.collidesWith(stage)
                    assert stage.collidesWith(obj)
                obj.unload()

        # Sensors and layers share narrow phase with the solver.
        probe = be.loadModel("sphere", pos=(0,.25,0))
        probe.addPhysics("kinematic",sensor=True)
        assert probe.onCollisionEnter()==[]
        probe.pos(2,.25,0)
        be.stepPhysics(.02)
        assert probe.onCollisionEnter()==[stage]
        probe.collisionMask(2)
        be.stepPhysics(.02)
        assert probe.onCollisionExit()==[stage]
        assert not probe.collidesWith(stage)
        probe.unload()

        # Changing transform or topology affects the very next query, before render().
        stage.pos(1,1,0)
        stage.scale(2,.5,1)
        assert cast(2) is None and cast(4)[1]==2
        stage.rotation(0,0,90)
        hit=be.raycast((5,5,0),(-1,0,0),5,4)
        assert hit[0] is stage and abs(hit[1]-4)<1e-6
        stage.rotation(0,0,0)
        stage.pos(0,0,0)
        stage.scale(1,1,1)
        stage.setVertices([(x,1,z) for x,y,z in stage.vertices()])
        assert cast(-2)[1]==2
        # Same bounds, different topology. A cached box cannot answer this.
        stage.setMesh([(-4,1,-3),(4,1,-3),(4,1,3),(-4,1,3)],[(0,2,1),(0,3,2)])
        assert cast(0)[1]==2
        stage.resetMesh()
        assert abs(cast(0)[1]-2.5)<1e-6
        stage.unload()

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/"ramp.obj"
            path.write_text("v 0 0 0\nv 4 2 0\nv 0 0 4\nf 1 2 3\n", encoding="ascii")
            ramp = be.loadModel(str(path))
            ramp.addPhysics("kinematic","mesh")
            assert be.raycast((3,3,3),down,10) is None
            assert abs(be.raycast((1,3,1),down,10)[1]-2.5)<1e-6
            ramp.velocity(0,1,0)
            be.stepPhysics(.5)
            assert abs(be.raycast((1,3,1),down,10)[1]-2)<1e-6
            twin=ramp.clone(pos=(10,0,0))
            twin.addPhysics("static","mesh")
            ramp.replaceMesh(be.loadModel("cube"))
            assert be.raycast((1,3,1),down,10) is None
            assert be.raycast((11,3,1),down,10)[0] is twin
            assert ramp.velocity()==(0,1,0)
            ramp.unload()
            twin.unload()
        # Clones of an unedited GPU mesh can share a tree. Edits and body
        # removal must remain independent.
        cubes = be.loadModel("cube").instances([(0,0,0), (10,0,0)])
        cubes.addPhysics("static", "mesh")
        assert be.overlapSphere((0,0,0),.1)==[]  # surfaces, no artificial filling
        assert be.raycast((0,0,0),(1,0,0),5)[1]==.5
        platform(cubes[0])
        assert be.raycast((0,2,0),down,5) is None
        assert be.raycast((10,2,0),down,5)[1]==1.5
        cubes.unload()
        assert be.raycast((10,2,0),down,5) is None
        # A character simultaneously touching a floor and a wall in one
        # model still has support, regardless of which triangle is visited first.
        corner=be.loadModel("cube")
        corner.setMesh([(-2,0,-2),(-2,0,2),(2,0,0),(0,0,-2),(0,0,2),(0,3,0)],
                       [(0,1,2),(3,4,5)])
        corner.addPhysics("static","mesh")
        actor=be.loadModel("capsule",pos=(.45,1,0))
        actor.addPhysics("dynamic","capsule",size=(1,2,1))
        actor.characterController()
        assert actor.isGrounded()
        be.stepPhysics(.2)
        assert actor.isGrounded() and actor.pos()[0]>=.4999,actor.pos()
        actor.unload()
        corner.unload()
        bad=be.loadModel("cube")
        bad.setMesh([(0,0,0),(1,0,0),(2,0,0)],[(0,1,2)])
        rejects(bad.addPhysics,"static","mesh")
        assert not bad.hasPhysics()
        bad.setVertex(2,(0,0,1))
        bad.addPhysics("static","mesh")
        assert be.raycast((.2,1,.2),down,2)
        bad.setVertex(2,(2,0,0))
        assert be.raycast((.2,1,.2),down,2) is None
        bad.removePhysics()
        assert not bad.hasPhysics()
    finally:
        be.quit()
    print("TRE_MESH_COLLISION_OK")


if __name__=="__main__":
    check()
