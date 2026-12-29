"""Camera-relative precision, persistent instance cells and atomic rebasing."""
from pathlib import Path
import ctypes
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
b.start(192,128)
b.setFPS(0)
b.setLighting(False)
b.windowColor((0,0,0))
origin=2.**40
b.camera.pos(origin,origin,origin+5)
base=b.loadModel("cube",pos=(origin,origin,origin),color=(255,0,0),lit=False)
batch=base.staticInstances([(origin-.25,origin,origin),(origin+.25,origin,origin)],scales=[(.25,.25,.25)]*2,cellSize=.125)
def capture():
    batch.render()
    b.renderScene()
    image=(ctypes.c_ubyte*(192*128*4))()
    gl.glReadPixels(0,0,192,128,0x1908,0x1401,image)
    assert gl.glGetError()==0
    b.flip()
    return bytes(image)
before=capture()
assert sum(r>128 for r in before[::4])>20
assert b.renderStats()["staticUploads"]==2
b.rebaseOrigin((origin,origin,origin))
assert b.camera.pos()==(0,0,5) and base.pos()==(0,0,0)
assert capture()==before
assert b.renderStats()["staticUploads"]==0
batch.update(0,(-.5,0,0))
assert capture()!=before
assert b.renderStats()["staticUploads"]==1

# A precision-losing rebase must not strand a cell's old membership.
base2=b.loadModel("cube")
far=base2.staticInstances([(.9,0,0)],cellSize=.3)
b.rebaseOrigin((2.**56,0,0))
far.update(0,(-2.**56+16,0,0))
b.rebaseOrigin((-2.**56,0,0))

# A finite requested offset can still overflow a finite world position.
# Reject the entire operation (including camera and earlier models).
first=b.loadModel("cube",pos=(1,2,3))
extreme=b.loadModel("cube",pos=(1e308,0,0))
camera=b.camera.pos()
try:
    b.rebaseOrigin((-1e308,0,0))
except (ValueError,OverflowError):
    pass
else:
    raise AssertionError("overflowing rebase was accepted")
assert first.pos()==(1,2,3)
assert extreme.pos()==(1e308,0,0)
assert b.camera.pos()==camera
b.quit()
print("REBASE_OK")
