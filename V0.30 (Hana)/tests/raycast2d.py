"""Exact HUD collider raycasts, masks and sensor behavior."""
import math
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be


def verify(b=be,call=lambda f,*a,**kw:f(*a,**kw)):
    b.start(320,240,"TRE 2D queries")
    b.setPhysicsAuto2D(False)
    try:
        assert call(b.raycast2D,(0,80),(1,0),200) is None
        # A visible shape without physics never participates.
        visual=b.loadHud("square",pos=(5,75),size=(10,10))
        rotated=b.loadHud("square",pos=(80,70),size=(40,20),rotation=45)
        rotated.addPhysics("static")
        call(rotated.collisionLayer,2)
        # At y=center, 45 degrees and half height 10 imply x=100-10*sqrt(2).
        distance=100-10*math.sqrt(2)
        hit=call(b.raycast2D,(0,80),(8,0),200,2)
        assert hit[0] is rotated and math.isclose(hit[1],distance,abs_tol=1e-5),hit
        assert math.isclose(hit[2][0],distance,abs_tol=1e-5) and hit[2][1]==80
        assert b.raycast2D((0,80),(1,0),distance-1,2) is None
        assert b.raycast2D((100,80),(0,1),20,2)==(rotated,0,(100,80))
        assert b.raycast2D((0,80),(1,0),200,1) is None
        assert b.raycast2D((0,80),(1,0),200,0) is None
        # Nearest sensor wins by default; its layer still filters query.
        circle=b.loadHud("circle",pos=(30,70),size=(20,20))
        circle.addPhysics("static",sensor=True)
        hit=b.raycast2D((0,80),(1,0),200)
        assert hit==(circle,30,(30,80)),hit
        # Not a bounding-box hit: outside circle near its upper-left corner.
        assert b.raycast2D((32,71),(0,1),1,1) is None
        circle.pos(45,70)
        assert b.raycast2D((0,80),(1,0),200,1)==(circle,45,(45,80))
        circle.collision(False)
        assert b.raycast2D((0,80),(1,0),200)[0] is rotated
        circle.collision(True)
        circle.removePhysics()
        assert b.raycast2D((0,80),(1,0),200)[0] is rotated
        # Underlying 2D solver already supports mutually accepted layer masks.
        trigger=b.loadHud("circle",pos=(90,70),size=(20,20))
        trigger.addPhysics("kinematic",sensor=True)
        assert trigger.collidesWith(rotated)
        call(trigger.collisionMask,1)
        assert not trigger.collidesWith(rotated)
        trigger.collisionMask(2)
        assert trigger.collidesWith(rotated)
        rotated.collisionMask(0)
        assert not trigger.collidesWith(rotated)
        # Query mask filters layer, not the object's simulation response mask.
        assert b.raycast2D((0,80),(1,0),200,2)[0] is rotated
        for o,v,d in (((0,0),(0,0),5),((float("nan"),0),(1,0),5),
                      ((0,0),(float("inf"),0),5),((0,0),(1,0),0),
                      ((0,0),(1,0),float("inf"))):
            try:b.raycast2D(o,v,d)
            except ValueError:pass
            else:raise AssertionError((o,v,d))
    finally:
        b.quit()
    print("RAYCAST2D_OK")


if __name__=="__main__":
    verify()
