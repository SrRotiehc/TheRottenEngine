"""Extruded scalable text has real depth, visible sides and hollow glyphs."""
import ctypes
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
path=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts/arial.ttf" if sys.platform=="win32" else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
font=be.loadFont(str(path),32)
be.start(192,128)
be.setFPS(0)
be.camera.pos(0,0,4)
be.camera.yaw(0)
be.camera.pitch(0)
be.camera.fov(60)
be.windowColor((0,0,0))
def capture(model):
    model.render()
    be.renderScene()
    image=(ctypes.c_ubyte*(192*128*4))()
    gl.glReadPixels(0,0,192,128,0x1908,0x1401,image)
    assert gl.glGetError()==0
    be.flip()
    return bytes(image)
letter=be.loadText3D("O",font,scale=2,depth=.5,lit=False,color=(255,0,0))
vertices=letter.vertices()
assert len(vertices)>20 and abs(max(p[2] for p in vertices)-min(p[2] for p in vertices)-.5)<1e-5
assert abs(max(p[0] for p in vertices)+min(p[0] for p in vertices))<1e-5
assert abs(max(p[1] for p in vertices)+min(p[1] for p in vertices))<1e-5
front=capture(letter)
assert sum(r>128 for r in front[::4])>20
assert front[(64*192+96)*4]<20, "O must retain its hole"
letter.rotation(0,90,0)
side=capture(letter)
assert side!=front and sum(r>128 for r in side[::4])>20
caption=be.loadText3D("Olá!\nAção",font,depth=.25)
assert isinstance(caption,be.Model)
clone=caption.clone(pos=(1,2,3))
assert clone.pos()==(1,2,3)
clone.addPhysics("static")
for value in (0,-1,float("inf"),float("nan")):
    try: be.loadText3D("A",font,depth=value)
    except ValueError: pass
    else: raise AssertionError(value)
try: be.loadText3D("  ",font)
except ValueError: pass
else: raise AssertionError("empty geometry accepted")
be.quit()
print("TEXT3D_OK")
