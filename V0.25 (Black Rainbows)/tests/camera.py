"""Verify legacy camera, unrestricted rotation and model attachments."""
import math
import ctypes
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

def near(a,b,eps=2e-5):
    assert math.dist(a,b)<eps, (a,b)
def fails(f,*args,**kwargs):
    try:
        f(*args,**kwargs)
    except (TypeError,ValueError,RuntimeError) as exc:
        assert "TRE" in str(exc),str(exc)
    else:
        raise AssertionError(f)

be.start(160,120)
be.setFPS(0)
be.setLighting(False)
cam=be.camera
cam.detach()
cam.pos(0,0,5)
cam.yaw(0)
cam.pitch(0)
cam.rotate(0,120)
assert cam.pitch()==89 and cam.roll()==0
cam.pitch(0)
cam.rotate(0,120,90,free=True)
assert cam.pitch()==120 and cam.roll()==90
near(cam.point(2),(0,-math.sqrt(3),6))
cam.rotate(0,-120,0,free=True)
near(cam.point(2,yaw=90),(0,-2,5))
near(cam.point(2,pitch=-90),(2,0,5))
old=(cam.yaw(),cam.pitch(),cam.roll())
fails(cam.rotate,0,0,float("nan"),free=True)
assert (cam.yaw(),cam.pitch(),cam.roll())==old
fails(cam.rotate,0,0,15)
assert (cam.yaw(),cam.pitch(),cam.roll())==old
# Ensure projected center agrees with point() at arbitrary free orientation.
cam.rotate(27,41,31,free=True)
cube=be.loadModel("cube",pos=cam.point(4),color=(255,10,20),lit=False)
be.windowColor((0,0,0))
cube.render()
be.renderScene()
gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
rgba=(ctypes.c_ubyte*4)()
gl.glReadPixels(80,60,1,1,0x1908,0x1401,rgba)
assert rgba[0]>200, list(rgba)
be.flip()
cam.rotate(0,0,free=False)
assert cam.roll()==0
cam.yaw(0)
cam.pitch(0)

# Keep: world position follows, independent aiming remains controllable.
anchor=be.loadModel("cube",pos=(2,3,4))
cam.attachTo(anchor,2)
assert cam.isAttached() and cam.pos()==(2,3,2)
anchor.pos(4,5,6)
assert cam.pos()==(4,5,4)
cam.rotate(20,30)
assert cam.yaw()==20 and cam.pitch()==30
fails(anchor.attachTo,cam)
assert not anchor.isAttached()
cam.detach()
assert not cam.isAttached() and cam.pos()==(4,5,4)
anchor.attachTo(cam)
fails(cam.attachTo,anchor)
anchor.detach()
# Copy: camera's orientation should agree with model's local direction,
# including roll and pitch, with zero camera correction.
cam.yaw(0)
cam.pitch(0)
anchor.rotation(27,89,132)
cam.attachTo(anchor,0,rotation="copy")
for yaw,pitch in [(0,0),(90,0),(0,-90),(25,30)]:
    near(cam.point(2,yaw,pitch),anchor.point(2,yaw,pitch))
held=be.loadModel("cube")
held.attachTo(cam,2,rotation="copy")
near(held.pos(),cam.point(2))
cam.detach()
held.detach()
cam.yaw(0)
cam.pitch(0)
cam.rotate(0,0)
cam.attachTo(anchor,4,rotation="face")
a=cam.pos()
b=anchor.pos()
p=cam.point(math.dist(a,b))
near(p,b)
cam.detach()
cam.yaw(0)
cam.pitch(0)
cam.rotate(0,0)
cam.attachTo(anchor,2,rotation="keep")
primary=be.currentWindow()
secondary=be.createWindow(160,120,"secondary")
be.useWindow(secondary)
assert not cam.isAttached()
cam.rotate(90,200,45,free=True)
# A model in the primary camera target chain must not be attached to any camera.
fails(anchor.attachTo,cam)
be.useWindow(primary)
assert cam.isAttached()
assert cam.roll()==0
be.useWindow(secondary)
assert cam.roll()==45 and cam.pitch()==200
be.closeWindow(secondary)
assert be.currentWindow()==primary and cam.isAttached()
anchor.unload()
assert not cam.isAttached()
be.quit()
print("CAMERA_FREE_ATTACH_OK")
