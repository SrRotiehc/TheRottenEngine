"""Persistent render texture captures 3D/HUD without presenting another frame."""
import ctypes
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
b.start(192,128)
b.setResolution(192,128)
b.setFPS(0)
b.setLighting(False)
b.camera.pos(0,0,5)
b.windowColor((0,0,0))
target=b.createRenderTarget(96,64)
other=b.createRenderTarget(16,16)
assert target.size()==(96,64)
cube=b.loadModel("cube",pos=(100,0,0),color=(0,255,0),lit=False,scale=2)
top=b.loadHud("square",pos=(0,0),size=(30,20),color=(255,0,0),transparent=False)
bottom=b.loadHud("square",pos=(0,44),size=(30,20),color=(0,0,255),transparent=False)
yellow=b.loadHud("square",pos=(96,0),size=(96,128),color=(255,255,0),transparent=False)
monitor=b.loadHud(target,pos=(0,0),size=(96,64),transparent=False,smooth=False)
screen=b.loadModel(texture=target,lit=False,scale=2,smooth=False)

def pixel(x,y):
    value=(ctypes.c_ubyte*4)()
    gl.glReadPixels(x,127-y,1,1,0x1908,0x1401,value)
    assert gl.glGetError()==0
    return tuple(value[:3])
def draw():
    assert b.resolution()==(96,64)
    b.camera.pos(100,0,5)
    cube.render()
    top.render()
    bottom.render()

yellow.render() # A prior window draw must survive target capture.
target.capture(draw,background=(12,34,56))
assert b.camera.pos()==(0,0,5)
assert b.resolution()==(192,128)
monitor.render()
b.renderScene()
assert pixel(10,10)==(255,0,0),pixel(10,10)
assert pixel(10,54)==(0,0,255),pixel(10,54)
assert pixel(48,32)==(0,255,0),pixel(48,32)
assert pixel(150,60)==(255,255,0),pixel(150,60)
b.flip()

# The same texture source works on a 3D object, without storage copies to CPU.
screen.render()
b.renderScene()
assert pixel(96,64)==(0,255,0),pixel(96,64)
b.flip()

# Each target retains its own camera, and failure does not publish a frame.
def abort():
    assert b.camera.pos()==(100,0,5)
    b.camera.pos(300,0,5)
    b.windowColor((255,0,255))
    top.render()
    raise LookupError("intentional abort")
try: target.capture(abort)
except LookupError: pass
else: raise AssertionError("callback exception swallowed")
assert b.camera.pos()==(0,0,5)
monitor.render()
b.renderScene()
assert pixel(48,32)==(0,255,0)
b.flip()
def no_edits():
    assert b.camera.pos()==(100,0,5)
    cube.render();top.render();bottom.render()
target.capture(no_edits)

# Sampling this target inside its own capture uses the previous completed
# frame, not its active GL color attachment (no undefined FBO feedback).
target.capture(monitor.render)
monitor.render()
b.renderScene()
assert pixel(10,10)==(255,0,0)
assert pixel(10,54)==(0,0,255)
assert pixel(48,32)==(0,255,0)
b.flip()

def rejects():
    for fn in (b.flip,b.quit,b.stop,lambda:b.setResolution(64,64),
               lambda:b.windowSize(64,64),lambda:b.rebaseOrigin((1,0,0)),
               lambda:target.resize(8,8),target.unload,
               lambda:other.capture(lambda:None)):
        try: fn()
        except RuntimeError: pass
        else: raise AssertionError("unsafe operation accepted in capture")
    cube.render()
target.capture(rejects)
assert b.running() and b.resolution()==(192,128)
assert b.windowSize()==(192,128)

# Origin changes between captures include the independent camera.
b.rebaseOrigin((100,0,0))
assert b.camera.pos()==(-100,0,5)
def rebased():
    assert b.camera.pos()==(0,0,5)
    cube.render()
target.capture(rebased)
b.camera.pos(0,0,5)
target.resize(64,32)
assert target.size()==(64,32)
assert monitor.imageSize()==(64,32)
target.capture(lambda:None,background=(24,48,72))
monitor.render()
b.renderScene()
assert pixel(48,32)==(24,48,72),pixel(48,32)
b.flip()
target.unload()
try: target.size()
except RuntimeError: pass
else: raise AssertionError("unloaded render texture still usable")
other.unload()
b.quit()
# External Python handles may survive context shutdown harmlessly.
del target,other
print("OFFSCREEN_OK")
