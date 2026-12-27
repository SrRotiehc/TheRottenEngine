"""Hana session, contact, query, group and presentation regressions."""
import argparse
import math
import random
import sys
import tempfile
import time
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--engine", type=Path, default=root/"Compilations")
args = parser.parse_args()
sys.path.insert(0,str(args.engine.resolve()))
import tre as b
assert Path(b.__file__).resolve().parent == args.engine.resolve()


def start(profile=None):
    b.setCompatibility(profile)
    b.start(320,240)
    b.setFPS(0)
    b.camera.pos(0,0,0)
    b.camera.yaw(0)
    b.camera.pitch(0)
    b.camera.fov(60)


def box(x=0, kind="static", sensor=True):
    obj=b.loadModel("cube",pos=(x,0,0))
    obj.addPhysics(kind,gravity=False,sensor=sensor)
    return obj


def frame():
    time.sleep(.02)
    b.flip()


def cleanup():
    fired=[]
    pending=[]
    def leave():
        pending.append(b.timer(.00001,lambda:fired.append(1),repeat=True))
    b.setScene(lambda:leave)
    b.restartScene()
    assert not pending[-1].active
    frame()
    assert not fired
    b.quit()
    assert not pending[-1].active
    start()
    frame()
    assert not fired
    obj=box()
    group=obj.group()
    member=group.spawn((0,0,0))
    error=ValueError("intentional cleanup failure")
    def fail():
        leave()
        raise error
    b.setScene(lambda:fail)
    with tempfile.TemporaryDirectory() as d:
        file=Path(d)/"one.obj"
        file.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        task=b.loadAsync("model",str(file))
        try:
            b.quit()
        except ValueError as raised:
            assert raised is error
        else:
            raise AssertionError("quit swallowed the scene error")
        assert task.ready() and b._workers is None
    assert not b.running() and not obj.hasPhysics() and b.gpuCapabilities() is None
    assert not pending[-1].active and not len(group) and not member.hasPhysics()
    start()
    frame()
    assert not fired and b.running()
    try:
        b.restartScene()
    except RuntimeError:
        pass
    else:
        raise AssertionError("quit kept the previous factory")


def contacts():
    # Test both the manual and automatic simulation paths.
    for automatic in (False,True):
        parent=box(0,"kinematic")
        child=box()
        goal=box(1.001 if automatic else 4)
        child.attachTo(parent)
        assert goal not in child.onCollisionEnter()
        parent.velocity(1 if automatic else 4,0,0)
        if automatic:
            b.setPhysicsAuto(True)
            for _ in range(4):
                frame()
                if parent.pos()[0]>.001:
                    break
        else:
            b.stepPhysics(1)
        assert child.collidesWith(goal) and goal in child.onCollisionEnter()
        b.stepPhysics(.01)
        assert goal not in child.onCollisionEnter() and goal in child.onCollisionStay()
        for m in (parent,child,goal):
            m.unload()
    a,c=box(),box()
    assert c in a.onCollisionEnter() and a in c.onCollisionEnter()
    a.removePhysics()
    a.addPhysics("static",sensor=True)
    assert c in a.onCollisionEnter()
    b.stepPhysics(.01)
    assert c in a.onCollisionStay() and c not in a.onCollisionEnter()
    assert a in c.onCollisionExit() and a in c.onCollisionEnter() and a not in c.onCollisionStay()
    a.removePhysics()
    b.stepPhysics(.01)
    assert a in c.onCollisionExit()


def solid_attachment():
    parent=box(0,"kinematic")
    child=box(0,sensor=False)
    child.attachTo(parent)
    obstacle=box(3,"dynamic",False)
    parent.velocity(3,0,0)
    b.stepPhysics(1)
    assert obstacle.pos()[0]>3.99,obstacle.pos()


def groups():
    template=b.loadModel("cube")
    def pair():
        a,c=template.group(),template.group()
        for g in (a,c):
            g.addPhysics("kinematic",sensor=True)
            g.spawn((0,0,0))
        return a,c
    a,c=pair()
    a.removeOnCollision(c)
    a.rule()
    frame()
    assert len(a)==len(c)==1
    for reverse in (False,True):
        a,c=pair()
        for g in (a,c):
            for x in (3,6):
                g.spawn((x,0,0))
        a.spawn((10,0,0))
        a.spawn((11,0,0))
        first,second=(c,a) if reverse else (a,c)
        first.removeOnCollision(second)
        second.removeOnCollision(first)
        frame()
        assert (len(a),len(c))==(2,0)
        assert [a[i].pos()[0] for i in (0,1)]==[10,11]
    dst=box()
    g=template.group()
    g.addPhysics("static")
    g.reserve(3)
    m=g.spawn((0,0,0))
    m.unload()
    assert len(g)==g.activeCount()==0 and not g.hits(dst)
    fresh=g.spawn((0,0,0))
    assert fresh is not m and g.hits(dst)==[0]
    m.unload()
    assert len(g)==1
    for g in (template.clone(count=2),template.instances([(0,0,0),(1,0,0)])):
        g.addPhysics()
        g[0].unload()
        assert len(g)==1 and g[0].hasPhysics()
        g[0].remove()
        assert not len(g)


def frozen():
    for kind in ("static","kinematic","dynamic"):
        g=b.loadModel("cube").group()
        g.addPhysics(kind,gravity=False)
        wall=g.spawn((2,0,0))
        if kind!="static":
            wall.velocity(2,0,0)
        body=box(0,"dynamic",False)
        body.velocity(4,0,0)
        g.pause()
        b.stepPhysics(.75)
        assert abs(body.pos()[0]-1)<1e-5 and wall.pos()[0]==2
        assert wall in b.overlapSphere((2,0,0),.1)
        body.unload()
        g.resume()
        if kind!="static":
            assert wall.velocity()==(2,0,0)
            b.stepPhysics(.5)
            assert abs(wall.pos()[0]-3)<1e-5
        g.clear()


def rays():
    for radius,depth in ((.0001,2),(.0001,20000),(1,1e8)):
        m=b.loadSphere(radius=radius,pos=(0,0,-depth))
        m.addPhysics("static")
        for x,y in ((.9,.9),(.6,.6),(1,0),(0,0)):
            q=((radius*x,radius*y,0),(0,0,-1),depth*2)
            hit=b.raycast(*q)
            assert b.raycastBatch([q])==[hit]
            if x*x+y*y>1:
                assert hit is None
            else:
                expected=depth-radius*math.sqrt(1-x*x-y*y)
                assert hit[0] is m and abs(hit[1]-expected)<max(1e-10,4*math.ulp(depth))
        assert b.raycast(m.pos(),(1,0,0),1)[1]==0
        m.unload()
    # Just beyond the cylinder, the endcap determines the hit distance.
    r=1e-4
    m=b.loadModel("cube",pos=(0,0,-10))
    m.addPhysics("static","capsule",size=(2*r,4*r,2*r))
    for dy in (-8e-8,0,8e-8):
        hit=b.raycast((0,r+dy,0),(0,0,-1),20)
        expected=10-math.sqrt(r*r-max(0,dy)**2)
        assert hit[0] is m and abs(hit[1]-expected)<1e-12,(hit,expected)
    m.unload()
    m=box()
    m.pos(0,0,-3)
    m.collisionLayer(2)
    m.collisionMask(0)
    for mask,expected in ((2,True),(1,False)):
        assert (b.raycast((0,0,0),(0,0,-1),10,mask) is not None)==expected
        assert (m in b.overlapCone((0,0,0),(0,0,-1),25,6,mask))==expected
        assert (m in b.overlapBox(m.pos(),(4,4,4),mask))==expected
        assert (m in b.overlapSphere(m.pos(),2,mask))==expected
    other=box()
    other.pos(*m.pos())
    assert not other.collidesWith(m)


def geometry():
    def top():
        return b.raycast((0,2,0),(0,-1,0),4)[2][1]
    for kind in ("auto","sphere"):
        m=b.loadSphere(radius=1)
        m.addPhysics("static",kind)
        assert abs(top()-1)<1e-6
        m.reshapeSphere(latitude=(-90,0))
        assert abs(top()-(0 if kind=="auto" else .5))<1e-6
        m.reshapeSphere(latitude=(-90,90))
        assert abs(top()-1)<1e-6
        m.unload()
    for kind in ("auto","box"):
        cube=b.loadModel("cube")
        cube.addPhysics("static",kind,size=(2,2,2),offset=(0,0,0))
        ray=((.9,.9,3),(0,0,-1),6)
        assert b.raycast(*ray)
        cube.replaceMesh(b.loadSphere(radius=1))
        assert (b.raycast(*ray) is None)==(kind=="auto")
        cube.replaceMesh(b.loadModel("cube"))
        assert b.raycast(*ray)
        cube.unload()


def projection():
    b.setLighting(False)
    b.windowColor((0,0,0))
    c=b.camera
    m=b.loadModel("cube",pos=(0,0,-3),scale=.2,color=(255,0,0),lit=False)
    random.seed(30)
    c.shake(.8,5,False)
    shifted=False
    for _ in range(4):
        m.render()
        w,h,pixels=b.captureFrame()
        centers=[(i%w+.5,i//w+.5) for i in range(w*h) if pixels[4*i]>150]
        assert centers
        mean=tuple(sum(axis)/len(centers) for axis in zip(*centers))
        visual=c.worldToScreen(m.pos())
        logical=c.worldToScreen(m.pos(),shake=False)
        assert math.dist(mean,visual[:2])<1.2,(mean,visual)
        assert math.dist(logical[:2],(w/2,h/2))<1e-6
        shifted |= math.dist(visual,logical)>4
        for flag,point in ((True,visual),(False,logical)):
            assert math.dist(c.screenToWorld(point[:2],point[2],shake=flag),m.pos())<1e-7
        b.flip()
    assert shifted


def aim():
    for mode in ("copy","face","keep"):
        for rotation in ((0,0,0),(30,50,20),(0,90,0)):
            parent=b.loadModel("cube",rotation=rotation)
            m=b.loadModel("cube")
            m.attachTo(parent,distance=2,rotation=mode)
            for direction in ((1,0,0),(0,0,1),(2,-3,4)):
                m.lookAt(tuple(x+y for x,y in zip(m.pos(),direction)))
                expected=tuple(x/math.hypot(*direction) for x in direction)
                assert math.dist(m.axes()[2],expected)<2e-5,(mode,rotation,m.axes(),expected)
            before=m.axes()[2]
            m.detach()
            assert math.dist(m.axes()[2],before)<2e-5


def resolution():
    b.setResolution(160,120)
    m=b.loadModel("cube",pos=(0,0,-3))
    for _ in range(60):
        m.render()
        b.flip()
        assert b.resolution()==(160,120)
    b.setDynamicResolution(True,minScale=.75,maxScale=.75)
    assert b.resolution()!=(160,120)
    b.setDynamicResolution(False)
    assert b.resolution()==(160,120)
    b.setFrameInterpolation(True)
    b.setResolution(144,108)
    b.flip()
    b.setFrameInterpolation(False)
    assert b.resolution()==(144,108)


for test in (cleanup,contacts,solid_attachment,groups,frozen,rays,geometry,projection,aim,resolution):
    start("legacy" if test is resolution else None)
    try:
        test()
        print(test.__name__,"OK",flush=True)
    finally:
        if b.gpuCapabilities() is not None:
            b.quit()
print("HANA_LOGIC_OK",sys.version.split()[0])
