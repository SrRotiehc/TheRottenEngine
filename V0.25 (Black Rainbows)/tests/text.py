"""Live FreeType sources can feed HUDs and 3D materials simultaneously."""
import ctypes
import os
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

def capture():
    be.renderScene()
    image=(ctypes.c_ubyte*(192*128*4))()
    gl.glReadPixels(0,0,192,128,0x1908,0x1401,image)
    assert gl.glGetError()==0
    be.flip()
    return bytes(image)

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
path=Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts/arial.ttf" if sys.platform=="win32" else Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
font=be.loadFont(str(path),24)
be.start(192,128)
be.setFPS(0)
be.camera.pos(0,0,5)
be.camera.yaw(0)
be.camera.pitch(0)
be.camera.fov(60)
be.windowColor((0,0,0))
label=be.loadText("Oi",font)
hud=be.loadHud(label,color=(255,0,0))
plane=be.loadModel(texture=label,lit=False,scale=2,color=(0,255,0))
assert plane.transparent()
plane.render()
hud.render()
first=capture()
assert max(first[::4])>128 and max(first[1::4])>128
width,height=hud.size()
label.text("Olá!\nAção")
assert hud.size()[0]>width and hud.size()[1]>height and hud.imageSize()==label.size()
plane.render()
hud.render()
second=capture()
assert second!=first and max(second[1::4])>128
label.text("")
plane.render()
hud.render()
assert max(capture()[::4])==0
label.text("A")
hud.size(32,32)
label.font(be.loadFont(str(path),32))
assert hud.size()==(32,32)
hud.renderInstances([(0,0),(96,30)],rotations=[0,45])
assert max(capture()[::4])>128
# Text changes must update collision geometry even before size() or render().
caption=be.loadText("I",font)
box=be.loadHud(caption)
target=be.loadHud("square",pos=(35,0),size=(5,5))
box.addPhysics("static")
target.addPhysics("static")
assert not box.collidesWith(target)
caption.text("MMMMMM")
assert box.collidesWith(target)
box.size(10,10)
caption.text("MMMMMMMM")
assert not box.collidesWith(target)
be.quit()
print("TEXT_OK")
