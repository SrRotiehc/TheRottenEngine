"""Automatic camera-relative GPU origin without rewriting logical world coordinates."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b
b.start(128,96)
b.setFPS(0)
b.setLighting(False)
b.windowColor((0,0,0))
anchor=2.**40
model=b.loadModel("cube",color=(255,0,0),lit=False)
stream=b.loadModel("cube",color=(0,255,0),lit=False)
target=b.createRenderTarget(128,96)

def scene(o):
    b.camera.pos(o,o,o+6)
    model.pos(o-.75,o,o)
    model.render()
    stream.renderInstances([(o+.75,o,o),(o+.75,o+1,o)],
                           scales=[(.65,.65,.65),(.5,.5,.5)])
    projected=b.camera.worldToScreen(model.pos())
    assert projected is not None
    back=b.camera.screenToWorld(projected[:2],projected[2])
    assert max(abs(x-y) for x,y in zip(back,model.pos())) < .001
    return b.captureFrame()[2]

try:
    local=scene(0)
    b.flip()
    remote=scene(anchor)
    assert remote==local
    assert model.pos()==(anchor-.75,anchor,anchor)
    assert b.camera.pos()==(anchor,anchor,anchor+6)
    assert sum(x>200 for x in remote[::4])>50
    assert sum(x>200 for x in remote[1::4])>50
    b.flip()
    saved=b.camera.pos()
    observed=[]
    target.capture(lambda: observed.append(scene(0)))
    target.capture(lambda: observed.append(scene(anchor)))
    assert observed[0]==observed[1]==local
    assert b.camera.pos()==saved
    assert model.pos()==(anchor-.75,anchor,anchor)
finally:
    b.quit()
print("FLOATING_VIEW_OK")
