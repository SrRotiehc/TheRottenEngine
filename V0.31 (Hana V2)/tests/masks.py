"""HUD-local alpha/luminance masks and transparent offscreen source-over."""
import ctypes
from pathlib import Path
import struct
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
b.start(128,96)
b.setFPS(0)
b.windowColor((0,0,0))
def pixel(x,y):
    value=(ctypes.c_ubyte*4)()
    gl.glReadPixels(x,95-y,1,1,0x1908,0x1401,value)
    assert gl.glGetError()==0
    return tuple(value[:3])
def finish():
    b.renderScene()
def near(got,expected):
    assert max(abs(a-d) for a,d in zip(got,expected))<=3,(got,expected)
def tga(path,left,right):
    # Top-origin, two RGBA columns; TGA payload is BGRA.
    def bgra(c):return bytes((c[2],c[1],c[0],c[3]))
    path.write_bytes(struct.pack("<BBB9xHHBB",0,0,2,2,2,32,40)+(bgra(left)+bgra(right))*2)
    return str(path)

with tempfile.TemporaryDirectory() as directory:
    directory=Path(directory)
    alpha=tga(directory/"alpha.tga",(255,255,255,128),(255,255,255,255))
    light=tga(directory/"light.tga",(0,0,0,255),(255,255,255,255))
    h=b.loadHud("square",size=(64,48),color=(255,0,0),opacity=.5,smooth=False)
    h.mask(alpha)
    h.render()
    finish()
    near(pixel(8,24),(64,0,0))
    near(pixel(56,24),(128,0,0))
    b.flip()
    h.mask(light,mode="luminance",invert=True)
    h.render()
    finish()
    near(pixel(8,24),(128,0,0))
    near(pixel(56,24),(0,0,0))
    b.flip()
    h.mask(None)
    h.render()
    finish()
    near(pixel(56,24),(128,0,0))
    b.flip()
    # Main crop does not redefine the mask coordinate system.
    base=tga(directory/"base.tga",(255,0,0,255),(0,255,0,255))
    image=b.loadHud(base,size=(64,48),smooth=False)
    image.region(.5,0,.5,1)
    image.mask(light,mode="luminance")
    image.render()
    finish()
    near(pixel(8,24),(0,0,0))
    near(pixel(56,24),(0,255,0))
    b.flip()

    # Keep the mask's source tile rect at submission, including deferred
    # layers, rather than sampling whatever tile happens to be current.
    sheet=b.spriteSheet(light,2,1)
    animation=sheet.animation([0,1],fps=8,autoplay=False)
    h.opacity(1)
    h.mask(animation,mode="luminance")
    h.layer("overlay")
    h.pos((0,0));h.render()
    animation.frame(1)
    h.pos((64,0));h.render()
    finish()
    near(pixel(8,24),(0,0,0))
    near(pixel(72,24),(255,0,0))
    b.flip()

    # Mixed batches preserve order and only merge compatible mask states.
    h.layer("auto");h.pos((0,0))
    h.mask(light,mode="luminance")
    solid=b.loadHud("square",pos=(32,0),size=(64,48),color=(0,0,255),smooth=False)
    b.setHudBatching(True)
    h.renderInstances([(0,0),(0,48)])
    solid.render()
    finish()
    near(pixel(40,24),(0,0,255))
    near(pixel(40,72),(255,0,0))
    b.flip()
    b.setHudBatching(False)

# A transparent target produces a straight-alpha texture source, not
# premultiplied RGB (a half-opacity red shape should blend once, not twice).
target=b.createRenderTarget(64,48)
red=b.loadHud("square",size=(32,48),color=(255,0,0),opacity=.5,smooth=False)
target.capture(red.render,transparent=True)
screen=b.loadHud(target,size=(64,48),smooth=False)
screen.render()
finish()
near(pixel(8,24),(128,0,0))
near(pixel(56,24),(0,0,0))
b.flip()
mask=b.loadHud("square",size=(64,48),color=(0,255,0),smooth=False)
mask.mask(target)
mask.render()
finish()
near(pixel(8,24),(0,128,0))
near(pixel(56,24),(0,0,0))
b.flip()
target.capture(lambda:(red.render(),red.render()),transparent=True)
mask.render()
finish()
near(pixel(8,24),(0,191,0))
b.flip()
# Capturing a live masked HUD into itself samples the last completed image.
target.capture(mask.render,transparent=True)
mask.render()
finish()
near(pixel(8,24),(0,191,0))
b.flip()
# Unsupported paths reject rather than publishing a misleading alpha image.
cube=b.loadModel("cube")
def effects():
    b.camera.blur(3)
    red.render()
for callback in (cube.render,effects):
    try:target.capture(callback,transparent=True)
    except ValueError:pass
    else:raise AssertionError("unsupported transparent capture accepted")
mask.render()
finish()
near(pixel(8,24),(0,191,0))
b.flip()
b.quit()
print("MASKS_OK")
