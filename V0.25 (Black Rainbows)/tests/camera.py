"""Verify legacy camera, unrestricted rotation and model attachments."""
import math
import struct
import tempfile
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

be.setRenderDepth(12000)  # setting is legal before start()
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
# Reset through normal mode, then test the axes with 90 and 180 degrees of roll.
def reset_orientation():
    cam.rotate(0,0,free=False)
    cam.yaw(0)
    cam.pitch(0)

reset_orientation()
cam.rotate(roll=90,free=True)
near(cam.point(2,yaw=90),(0,-2,5))
near(cam.point(2,pitch=-90),(2,0,5))
cam.rotate(yaw=90,free=True)
near(cam.point(2),(0,-2,5))
cam.rotate(yaw=-90,free=True)
near(cam.point(2),(0,0,3))
cam.rotate(pitch=90,free=True)
near(cam.point(2),(-2,0,5))
cam.rotate(pitch=-90,free=True)
near(cam.point(2),(0,0,3))
reset_orientation()
cam.rotate(roll=180,free=True)
cam.rotate(yaw=90,free=True)
near(cam.point(2),(-2,0,5))
reset_orientation()
cam.rotate(roll=180,free=True)
cam.rotate(pitch=90,free=True)
near(cam.point(2),(0,2,5))

# Each incremental free turn is local, even after crossing a vertical pole.
# Compare all three axes against an independent rotation of the previous frame.
def axis(yaw=0,pitch=0):
    return tuple(v-p for v,p in zip(cam.point(1,yaw,pitch),cam.pos()))
def basis():
    return (axis(90,0),axis(0,-90),axis(180,0))
def local_turn(dy,dp,dr):
    old=basis()
    y,p,r=map(math.radians,(dy,dp,dr))
    def expected(v):
        x,z=v[0]*math.cos(r)+v[1]*math.sin(r),v[2]
        u=-v[0]*math.sin(r)+v[1]*math.cos(r)
        u,z=u*math.cos(p)+z*math.sin(p),-u*math.sin(p)+z*math.cos(p)
        x,z=x*math.cos(y)-z*math.sin(y),x*math.sin(y)+z*math.cos(y)
        return tuple(old[0][i]*x+old[1][i]*u+old[2][i]*z for i in range(3))
    cam.rotate(dy,dp,dr,free=True)
    for i,v in enumerate(basis()):
        near(v,expected(tuple(float(j==i) for j in range(3))),7e-5)

reset_orientation()
for turn in [(0,90,0),(0,0,37),(20,0,0),(0,-110,0),(70,120,55),
             (-30,11,8),(0,90,0),(180,0,0),(0,0,180)]*5:
    local_turn(*turn)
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
local_turn(0,0,90)
local_turn(35,0,0)
local_turn(0,-40,0)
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
# Test far plane using real pixels, not just a Python value. The camera
# points down -Z and a cube beyond the former 5000-unit clip is clearly visible.
reset_orientation()
cam.pos(0,0,5)
far=be.loadModel("cube",pos=(0,0,-7995),scale=300,color=(255,25,15),lit=False)
close=be.loadModel("cube",pos=(0,0,2),color=(255,25,15),lit=False)
def pixel(model,instances=False):
    if instances: model.renderInstances([model.pos()])
    else: model.render()
    be.renderScene()
    gl.glReadPixels(80,60,1,1,0x1908,0x1401,rgba)
    red=rgba[0]
    assert gl.glGetError()==0
    be.flip()
    return red

assert pixel(far)>200  # the pre-start setting survived creation and window switches
be.setRenderDepth()
assert pixel(far)==0
be.setRenderDepth(12000)
assert pixel(far)>200 and pixel(far,True)>200
assert pixel(close)>200

# The back layer must never cover the nearer one, regardless of draw order.
with tempfile.TemporaryDirectory() as folder:
    image=Path(folder)/"white.tga"
    image.write_bytes(bytes((0,0,2))+bytes(9)+struct.pack("<HHBB",2,2,24,32)+b"\xff"*12)
    front=be.loadModel("plane",str(image),scale=4000,color=(255,0,0),lit=False)
    back=be.loadModel("plane",str(image),scale=4000,color=(0,0,255),lit=False)
    be.setRenderDepth(20000)
    for distance in (19000,19990,19999):
        front.pos(0,0,5-distance)
        back.pos(0,0,5-distance-0.25)
        for order in [(front,back),(back,front)]:
            for layer in order:
                if layer is back: layer.renderInstances([layer.pos()])
                else: layer.render()
            be.renderScene()
            gl.glReadPixels(80,60,1,1,0x1908,0x1401,rgba)
            assert rgba[0]>240 and rgba[2]<10, (distance, list(rgba))
            be.flip()
    # Change the far plane and move the camera with a lit shadow caster.
    # The near layer is now at exactly 20000 units, inside the longer range.
    be.setRenderDepth(25000)
    be.setLighting(True)
    caster=be.loadModel("cube",pos=(-1,0,1))
    front.pos(0,0,-19995)
    back.pos(0,0,-19995.25)
    for x in (0,0.5,1):
        cam.pos(x,0,5)
        caster.render()
        back.renderInstances([back.pos(),(5000,0,-19995.25)])
        front.render()
        be.renderScene()
        gl.glReadPixels(80,60,1,1,0x1908,0x1401,rgba)
        assert rgba[0]>240 and rgba[2]<10 and gl.glGetError()==0, list(rgba)
        be.flip()
    cam.pos(0,0,5)
    caster.unload()
    be.setLighting(False)
    be.setRenderDepth(20000)
    front.transparent(True)
    assert pixel(front)>240
    front.pos(0,0,5-20001)
    assert pixel(front)==0
    front.unload()
    back.unload()
be.setRenderDepth(12000)

# Far plane is saved independently with each window, and new windows default
# to 5000 even when the main window uses a larger distance.
depth_window=be.createWindow(160,120,"Depth")
be.useWindow(depth_window)
assert pixel(far)==0
be.setRenderDepth(16000)
assert pixel(far)>200
be.useWindow(primary)
assert pixel(far)>200
be.closeWindow(depth_window)
be.setRenderDepth(1000)
assert pixel(far)==0 and pixel(close)>200
# Changing depth after a draw would mix incompatible depth mappings.
close.render()
fails(be.setRenderDepth,12000)
be.setRenderDepth(1000)  # identical settings can safely be repeated
be.flip()
be.setRenderDepth(12000)
assert pixel(far)>200
# Changing the FOV, resolution and camera direction still uses the new plane.
cam.fov(70)
be.setResolution(160,120)
cam.rotate(90,0,free=True)
far.pos(cam.point(8000))
assert pixel(far)>200
be.setRenderDepth()
assert pixel(far)==0
be.quit()
print("CAMERA_FREE_ATTACH_OK")
print("RENDER_DEPTH_OK")

# Start a fresh context. Verify actual pixels in both projection modes.
be.start(160,120)
be.setFPS(0)
be.setLighting(False)
be.windowColor((0,0,0))
reset_orientation()
cam.pos(0,0,5)
cam.fov(60)
tile=be.loadModel("plane",scale=2,color=(240,80,20),lit=False)
badge=be.loadHud("square",pos=(75,55),size=(10,10),color=(255,0,0))

def rgb(x=80,y=60):
    gl.glReadPixels(x,y,1,1,0x1908,0x1401,rgba)
    assert gl.glGetError()==0
    return tuple(rgba[:3])

def draw(x=80,y=60):
    tile.render()
    be.renderScene()
    value=rgb(x,y)
    be.flip()
    return value

def color(actual,want):
    assert max(abs(a-b) for a,b in zip(actual,want))<=2,(actual,want)

assert cam.zoom()==1 and cam.filter()=="none"
color(draw(110),(0,0,0))
cam.zoom(2)
color(draw(110),(240,80,20))
assert be.renderStats()["cameraPasses"]==0 and cam.fov()==60
cam.zoom(1)
cam.blur(6)
assert 5<draw(102)[0]<115 and be.renderStats()["cameraPasses"]==2
cam.blur(0)
for depth in (5000,20000):
    be.setRenderDepth(depth)
    cam.focus(5,range=1,blur=8)
    assert draw(100)[0]>230
    cam.focus(10,range=1,blur=8)
    assert 100<draw(100)[0]<210
cam.focus(0)
be.setRenderDepth()
cam.saturation(0)
gray=draw()
assert max(gray)-min(gray)<=1
cam.resetEffects()
cam.contrast(0)
color(draw(),(128,128,128))
cam.resetEffects()
cam.filter("invert")
tile.render()
be.renderScene()
color(rgb(),(15,175,235))
be.renderScene()
color(rgb(),(15,175,235))
assert be.renderStats()["cameraPasses"]==1
be.flip()
assert be.renderStats()["cameraPasses"]==1
cam.filterStrength(.5)
color(draw(),(128,128,128))
cam.filterStrength(1)
for batch in (False,True):
    be.setHudBatching(batch)
    for include in (False,True):
        cam.includeHud(include)
        tile.render()
        badge.render()
        be.renderScene()
        color(rgb(),(0,255,255) if include else (255,0,0))
        color(rgb(92),(15,175,235))
        be.flip()
be.setHudBatching(False)
cam.includeHud(False)
for fn,args in [(cam.focus,(1,0)),(cam.blur,(-1,)),(cam.zoom,(0,)),
                (cam.filter,("unknown",)),(cam.filterStrength,(1.1,)),
                (cam.gamma,(float("inf"),)),(cam.contrast,(float("nan"),))]:
    fails(fn,*args)
assert cam.filter()=="invert"
with tempfile.TemporaryDirectory() as folder:
    path=Path(folder)/"tinta-azul.glsl"
    path.write_text("vec3 filterColor(vec3 c, vec2 p) { return c.bgr*params; }")
    cam.loadFilter(str(path))
    cam.filterParams(1,.5,1)
    path.write_text("broken shader")
    fails(cam.loadFilter,str(path))
    fails(cam.loadFilter,str(path)+".missing")
    assert cam.filter()==str(path)
    color(draw(),(20,40,240))
    cam.filterParams(1,1,1)
    color(draw(),(20,80,240))
    be.setResolution(128,96)
    tile.render()
    first=be.currentWindow()
    second=be.createWindow(160,120,"Filters")
    be.useWindow(second)
    assert cam.filter()=="none" and cam.zoom()==1
    cam.filter("invert")
    tile.render()
    be.useWindow(first)
    be.renderScene()
    color(rgb(64,48),(20,80,240))
    be.flip()
    assert be.renderStats()["cameraPasses"]==2
    be.useWindow(second)
    color(draw(),(15,175,235))
    be.closeWindow(second)
    assert cam.filter()==str(path)
    be.setResolution()
    color(draw(),(20,80,240))
    be.quit()
be.start(160,120)
assert cam.filter()=="none" and cam.filterParams()==(0,0,0)
cam.filter("grayscale")
be.flip()
assert be.renderStats()["cameraPasses"]==1
be.quit()
print("CAMERA_EFFECTS_OK")
