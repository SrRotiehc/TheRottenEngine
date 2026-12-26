"""Exercise the Hana extension in a new window after the legacy API audit."""
import math


def verify(b, call):
    b.start(240,180)
    b.setFPS(0)
    try:
        p=b.loadModel('capsule')
        p.addPhysics('dynamic','capsule',size=(1,2,1))
        call(p.characterController)
        ground=b.loadModel('cube',pos=(0,-1.5,0))
        ground.addPhysics(size=(16,1,16),body="static")
        assert call(p.crouch) and call(p.crouch,False)
        assert call(p.jump,3)
        call(p.walk,1,-1,4)
        b.stepPhysics(.2)
        assert math.isclose(math.hypot(p.velocity()[0],p.velocity()[2]),4)
        call(p.collisionMask,3)
        call(p.collisionLayer,2)
        p.pos(0,0,-4)
        assert call(b.raycast,(0,0,0),(0,0,-3),10,2)[0] is p
        assert call(b.overlapBox,p.pos(),(1,1,1),2)==[p]
        assert call(b.overlapSphere,p.pos(),1,2)==[p]
        assert call(b.overlapCone,(0,0,0),(0,0,-1),25,6,2)==[p]
        seed=b.loadModel('cube')
        a=call(seed.group)
        call(a.reserve,16)
        a.addPhysics("kinematic",sensor=True)
        call(a.collisionMask,3)
        call(a.collisionLayer,1)
        item=call(a.spawn,p.pos())
        assert call(a.activeCount)==1 and p in call(item.onCollisionEnter)
        b.stepPhysics(.01)
        assert p in call(item.onCollisionStay)
        p.pos(20,20,20)
        b.stepPhysics(.01)
        assert p in call(item.onCollisionExit)
        a.rule(move=(1,0,0))
        call(a.pause)
        pos=item.pos()
        b.flip()
        assert item.pos()==pos
        call(a.resume)
        other=seed.group()
        other.addPhysics("kinematic",sensor=True)
        other.spawn(pos)
        assert other.hits(a)==[item]
        call(a.removeOnCollision,other)
        b.flip()
        assert len(a)==0
        call(other.clear)
        call(b.timeScale,.5)
        call(b.pause,True)
        b.flip()
        assert call(b.isPaused) and call(b.rawDeltaTime)>=0 and not b.deltaTime()
        counts=[]
        call(b.setScene,lambda:counts.append(1))
        call(b.restartScene)
        assert counts==[1,1] and not b.isPaused()
        handle=call(b.timer,1,lambda:counts.append(1))
        call(handle.cancel)
        assert call(b.lerp,(0,0),(2,4),.5)==(1.,2.)
        c=b.camera
        c.pos(0,0,0)
        call(c.move,z=-1)
        assert call(c.axes)==(call(c.right),call(c.up),call(c.forward))
        assert call(c.distanceTo,p)>0
        target=c.point(3)
        u,v,d=call(c.worldToScreen,target)
        assert math.dist(call(c.screenToWorld,(u,v),d),target)<1e-4
        call(c.shake,.05)
        call(seed.lookAt,c)
        group=call(b.hudGroup,[b.loadHud("square")])
        call(group.shake)
        call(group.move,10,10)
        call(group.render)
        b.flip()
    finally:
        b.quit()
