"""Planar physics, transform links and independent window state."""
import ctypes
import math
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

def near(x,y):
    assert math.dist(x,y)<1e-5,(x,y)

def physics():
    be.setPhysicsAuto2D(False)
    assert be.getGravity2D()==(0,980)
    be.setGravity2D((0,400))
    ball=be.loadHud("circle",pos=(10,0),size=(20,20))
    floor=be.loadHud("square",pos=(0,90),size=(120,12))
    ball.addPhysics(mass=2)
    floor.addPhysics("static")
    be.stepPhysics2D(1)
    near(ball.pos(),(10,70))
    assert ball.isGrounded() and ball.collidesWith(floor)
    ball.applyImpulse((10,-80))
    near(ball.velocity(),(5,-40))
    be.stepPhysics2D(.05)
    assert ball.pos()[1]<70
    ball.collision(False)
    be.stepPhysics2D(.5)
    assert ball.pos()[1]>90 and not ball.collidesWith(floor)
    ball.removePhysics()
    assert not ball.hasPhysics()
    ball.addPhysics("kinematic",sensor=True)
    ball.velocity(15,0)
    ball.pos(12,85)
    be.stepPhysics2D(.2)
    near(ball.pos(),(15,85))
    assert ball.collidesWith(floor)
    ball.unload()
    floor.rotation(90)
    box=be.loadHud("square",pos=(55,45),size=(10,10))
    box.addPhysics(gravity=False)
    assert box.collidesWith(floor)
    be.stepPhysics2D(.05)
    assert abs(box.pos()[0]-55)>5
    assert be.getGravity()==(0,-9.81,0)
    print("PLANAR_OK")

def links():
    parent=be.loadModel("cube",pos=(1,3,4),rotation=(21,65,33))
    child=be.loadModel("plane",rotation=(11,12,13))
    child.attachTo(parent,4,yaw=50)
    near(child.pos(),parent.point(4,50))
    near(child.rotation(),(11,12,13))
    child.attachmentRotation("copy")
    parent.rotate(3,15,22)
    near(child.rotation(),parent.rotation())
    child.attachmentRotation("face")
    near(child.axes()[2],tuple((a-b)/4 for a,b in zip(parent.pos(),child.pos())))
    try: parent.attachTo(child,1)
    except ValueError: pass
    else: raise AssertionError("attachment cycle accepted")
    child.attachTo(be.camera,2,rotation="copy")
    be.camera.rotate(10,20)
    near(child.point(3),be.camera.point(5))
    near(child.pos(),be.camera.point(2))
    child.detach()
    saved=child.pos()
    be.camera.rotate(10,20)
    near(child.pos(),saved)
    child.attachTo(parent,1)
    parent.unload()
    assert not child.isAttached()
    anchor=be.loadModel("cube",pos=(0,-1,0))
    platform=be.loadModel("cube")
    platform.attachTo(anchor,0)
    platform.addPhysics("static")
    player=be.loadModel("cube")
    player.addPhysics()
    assert player.isGrounded()
    anchor.pos(10,-1,0)
    assert not player.isGrounded()
    anchor.pos(0,-1,0)
    assert player.isGrounded()
    print("ATTACHMENTS_OK")

def windows():
    a=be.currentWindow()
    be.setResolution(140,100)
    be.camera.pos(1,2,3)
    b=be.createWindow(210,150,"Other",True)
    assert be.windows()==[a,b] and be.currentWindow()==a
    q=be.loadHud("square",size=(40,40))
    gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
    def pixel(x,y):
        be.renderScene()
        data=(ctypes.c_ubyte*4)()
        gl.glReadPixels(x,y,1,1,0x1908,0x1401,data)
        assert gl.glGetError()==0
        return tuple(data[:3])
    q.render(color=(230,30,10))
    be.useWindow(b)
    assert be.windowTitle()=="Other"
    be.windowTitle("Second")
    be.setResolution(160,120)
    be.camera.pos(7,8,9)
    q.render(color=(10,40,250))
    be.useWindow(a)
    assert be.camera.pos()==(1,2,3) and be.windowTitle()=="First"
    assert pixel(10,90)==(230,30,10)
    be.useWindow(b)
    assert be.camera.pos()==(7,8,9) and be.windowTitle()=="Second"
    assert pixel(10,110)==(10,40,250)
    be.flip()
    assert be.currentWindow()==b
    be.closeWindow(b)
    assert not be.windowOpen(b) and be.currentWindow()==a and be.running()
    q.render()
    be.flip()
    be.closeWindow(a)
    assert not be.running() and not be.windows()
    print("WINDOWS_OK")

be.start(200,150,"First")
be.setFPS(0)
physics()
links()
windows()
be.quit()
