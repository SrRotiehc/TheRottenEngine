"""Exact parity between batched and individual ray queries, after live edits."""
import gc
import math

def verify(b, call=lambda fn,*a,**kw:fn(*a,**kw)):
    b.start(96,64)
    b.setPhysicsAuto(False)
    b.setFPS(0)
    try:
        first=b.loadModel("cube",pos=(0,0,0))
        second=b.loadModel("cube",pos=(0,0,0))
        second.addPhysics("static",size=(1,1,1))
        first.addPhysics("static",size=(1,1,1))
        k=b.loadModel("sphere",pos=(0,0,-4))
        k.addPhysics("kinematic",collider="sphere",size=(1,1,1))
        d=b.loadModel("capsule",pos=(6,0,0))
        d.addPhysics("dynamic",collider="capsule",size=(1,2,1))
        d.collisionLayer(8)
        others=[]
        for i in range(64):
            model=b.loadModel("cube",pos=(8+i*2,0,0))
            model.addPhysics("static",size=(1,1,1))
            others.append(model)
        rays=[
            ((0,5,0),(0,-3,0),10),
            ((0,0,0),(1,0,0),1),
            ((0,5,0),(0,-1,0),4),
            ((0,5,0),(0,-1,0),10,2),
            ((0,5,0),(0,-1,0),10,0),
            ((0,5,-4),(0,-2,0),10),
            ((6,5,0),(0,-1,0),10,8),
            ((10,5,0),(0,-1,0),10),
        ]
        def batch(query=rays,mask=0xffffffff):
            return call(b.raycastBatch,query,mask=mask)
        def check(query=rays,mask=0xffffffff):
            # Run batch first: independent calls must not warm/sync its index.
            actual=batch(query,mask)
            expected=[b.raycast(*spec) if len(spec)==4 else b.raycast(*spec,mask) for spec in query]
            assert type(actual) is list and len(actual)==len(expected)
            for a,e in zip(actual,expected):
                if e is None:
                    assert a is None
                else:
                    assert a[0] is e[0] and a[1:]==e[1:],(a,e)
            return actual
        result=check()
        assert result[0][0] is first and result[0][1]==4.5
        assert result[1][1]==0
        assert result[2] is None and result[4] is None
        assert result[6][0] is d
        # Reverse attachments and equal-distance ties are stable.
        first.collision(False)
        assert check()[0][0] is second
        first.collision(True)
        first.collisionLayer(2)
        assert check(mask=1)[0][0] is second
        assert check(mask=2)[0][0] is first
        first.pos(-5,0,0);first.rotation(0,0,90);first.scale(2,2,2)
        rays.append(((-5,5,0),(0,-1,0),10,2))
        assert check()[-1][0] is first
        k.pos(0,0,-7);d.pos(6,4,0)
        check()
        parent=b.loadModel("cube",pos=(0,4,0))
        follower=b.loadModel("cube")
        follower.attachTo(parent,0,rotation="keep")
        follower.addPhysics("static",size=(1,1,1))
        assert check()[0][0] is follower
        parent.pos(-12,4,0)
        rays.append(((-12,5,0),(0,-1,0),10))
        assert check()[-1][0] is follower
        second.removePhysics()
        assert check()[0] is None
        clone=first.clone(pos=(0,0,0))
        clone.addPhysics("static",size=(1,1,1))
        assert check()[0][0] is clone
        clone.unload()
        assert check()[0] is None
        transient=b.loadModel("cube",pos=(0,0,0))
        transient.addPhysics("static",size=(1,1,1))
        assert check()[0][0] is transient
        del transient
        gc.collect()
        assert check()[0] is None
        b.rebaseOrigin((100000,0,-100000))
        shifted=[((s[0][0]-100000,s[0][1],s[0][2]+100000),*s[1:]) for s in rays]
        check(shifted)
        assert batch([])==[]
        # No valid prefix is queried when a later entry fails validation.
        b.flip()
        try: b.raycastBatch([shifted[0],((0,0,0),(0,0,0),10)])
        except ValueError: pass
        else: raise AssertionError("zero direction accepted")
        b.flip()
        assert b.renderStats()["collisionChecks"]==0
        class Oversized:
            def __len__(self): return 65537
            def __getitem__(self,i): raise AssertionError("oversized batch indexed")
        for malformed in (
            Oversized(),[(0,0,0)], [((0,0,0),(1,0,0),0)],
            [((0,0,math.nan),(1,0,0),1)], [((0,0,0),(1,0,0),math.inf)],
            [((0,0,0),(1,0,0),1,-1)], [((0,0,0),(1,0,0),1,1<<32)],
            [((0,0,0),(1,0),1)], "rays",
        ):
            try: b.raycastBatch(malformed)
            except (ValueError,TypeError,OverflowError): pass
            else: raise AssertionError("invalid ray batch accepted")
        check(shifted)
    finally:
        b.quit()

if __name__=="__main__":
    from pathlib import Path
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("RAYCAST_BATCH_OK")
