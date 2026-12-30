"""Public raycast equivalence for live model edits and collider lifecycle."""
import gc
import math

def verify(b, call=lambda fn,*a,**kw:fn(*a,**kw)):
    b.start(96,64)
    b.setPhysicsAuto(False)
    try:
        first=b.loadModel("cube",pos=(0,0,0))
        second=b.loadModel("cube",pos=(0,0,0))
        # Attach in reverse registration order: equal distances must still
        # return first, irrespective of BVH ordering and body storage.
        second.addPhysics("static",size=(1,1,1))
        first.addPhysics("static",size=(1,1,1))
        others=[]
        for i in range(80):
            obj=b.loadModel("cube",pos=(5+i*2,0,0))
            obj.addPhysics("static",size=(1,1,1))
            others.append(obj)
        def ray(p=(0,5,0),v=(0,-1,0),distance=10,mask=0xffffffff):
            return call(b.raycast,p,v,distance,mask)
        result=ray()
        assert result[0] is first and result[1]==4.5 and result[2]==(0,.5,0)
        first.collision(False)
        assert ray()[0] is second
        first.collision(True)
        first.collisionLayer(2)
        assert ray(mask=2)[0] is first and ray(mask=1)[0] is second
        assert ray((0,0,0),(1,0,0),1,2)[1]==0
        first.pos(-5,0,0)
        first.rotation(0,0,90)
        first.scale(2,2,2)
        assert ray()[0] is second
        result=ray((-5,5,0),mask=2)
        assert result[0] is first and math.isclose(result[1],4,abs_tol=1e-7)
        parent=b.loadModel("cube",pos=(0,4,0))
        follower=b.loadModel("cube",pos=(0,0,0))
        follower.attachTo(parent,0,rotation="keep")
        follower.addPhysics("static",size=(1,1,1))
        assert ray()[0] is follower
        parent.pos(-10,4,0)
        assert ray()[0] is second
        assert ray((-10,5,0))[0] is follower
        k=b.loadModel("sphere",pos=(0,3,0))
        k.addPhysics("kinematic",collider="sphere",size=(1,1,1))
        assert ray()[0] is k
        k.pos(0,8,0)
        assert ray()[0] is second
        second.removePhysics()
        assert ray() is None
        clone=first.clone(pos=(0,0,0))
        clone.addPhysics("static",size=(1,1,1))
        assert ray()[0] is clone
        clone.unload()
        assert ray() is None
        model=b.loadModel("cube",pos=(0,0,0))
        model.addPhysics("static",size=(1,1,1))
        assert ray()[0] is model
        del model
        gc.collect()
        assert ray() is None
        b.rebaseOrigin((100000,0,-100000))
        assert ray((-100005,5,100000),mask=2)[0] is first
    finally:
        b.quit()

if __name__=="__main__":
    from pathlib import Path
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("RAYCAST_BROADPHASE_OK")
