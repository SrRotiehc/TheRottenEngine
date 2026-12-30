"""Fast geometry swaps preserve object identity, body state and shared assets."""
from pathlib import Path
import ctypes
import sys
import struct
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
b.start(192,128)
b.setFPS(0)
b.setLighting(False)
b.setPhysicsAuto(False)
b.camera.pos(0,0,5)
b.windowColor((0,0,0))
def capture(model):
    model.render()
    b.renderScene()
    image=(ctypes.c_ubyte*(192*128*4))()
    gl.glReadPixels(0,0,192,128,0x1908,0x1401,image)
    assert gl.glGetError()==0
    b.flip()
    return bytes(image)
small=b.loadModel("cube",color=(255,0,0),lit=False)
big=b.loadSphere(radius=1.5,segments=16,rings=8,color=(0,255,0),pos=(7,8,9),lit=False)
before=capture(small)
clone=small.clone()
small.addPhysics("dynamic","box",gravity=False)
small.velocity(1,2,3)
small.collisionLayer(8)
small.collisionMask(4)
small.opacity(.75)
probe=b.loadModel("cube",pos=(1.25,0,0),scale=.2)
probe.addPhysics("static","box")
probe.collisionLayer(4)
probe.collisionMask(8)
assert not small.collidesWith(probe)
small.replaceMesh(big)
assert small.pos()==(0,0,0) and small.rotation()==(0,0,0) and small.color()==(255,0,0)
assert small.velocity()==(1,2,3) and small.opacity()==.75
assert small.collidesWith(probe), "auto dimensions must match new mesh while retaining body and mask"
after=capture(small)
assert after!=before and sum(r>128 for r in after[::4])>sum(r>128 for r in before[::4])
assert capture(clone)==before, "clones retain the old GPU geometry"
# Explicit dimensions and offset stay fixed.
fixed=b.loadModel("cube")
fixed.addPhysics("dynamic","box",gravity=False,size=(.4,.4,.4),offset=(.1,0,0))
fixed.collisionLayer(8)
fixed.collisionMask(4)
fixed.replaceMesh(big)
assert not fixed.collidesWith(probe)

# Source texture/ranges can replace the receiver's original material, but
# source tint, position and per-instance settings must never overwrite it.
solid=b.loadModel("sphere",color=(0,255,0),pos=(8,0,0))
small.replaceMesh(solid,keepMaterial=False)
assert small.color()==(255,0,0) and small.pos()==(0,0,0)
solid.unload()
assert sum(r>128 for r in capture(small)[::4])>0
small.replaceMesh(clone)
assert not small.collidesWith(probe)
small.replaceMesh(big)
assert small.collidesWith(probe)
# A pending animated model is not a compatible mesh source or destination.
animated=b.loadModel(str(Path(__file__).resolve().parents[1]/"Scout.gltf"))
try:
    small.replaceMesh(animated)
except ValueError:
    pass
else:
    raise AssertionError("animated source accepted")
assert small.collidesWith(probe) and small.velocity()==(1,2,3)
try:
    animated.replaceMesh(clone)
except ValueError:
    pass
else:
    raise AssertionError("animated receiver accepted")

# Use real material textures, not tint alone, to verify keepMaterial.
with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)
    def tga(name,rgb):
        file=path/name
        file.write_bytes(struct.pack("<BBB9xHHBB",0,0,2,2,2,24,32)+bytes(reversed(rgb))*4)
        return str(file)
    a=b.loadModel("cube",texture=tga("red.tga",(255,0,0)),lit=False)
    d=b.loadModel("sphere",texture=tga("green.tga",(0,255,0)),color=(0,0,255),lit=False)
    def center(model):
        img=capture(model)
        i=(64*192+96)*4
        return tuple(img[i:i+3])
    a.replaceMesh(d)
    assert center(a)==(255,0,0), center(a)
    a.replaceMesh(d,keepMaterial=False)
    assert center(a)==(0,255,0) and a.color()==(255,255,255), center(a)
    # Multi-material ranges belong to their original index topology.
    (path/"multi.mtl").write_text("newmtl a\nKd 1 0 0\nnewmtl b\nKd 0 1 0\n")
    (path/"multi.obj").write_text("mtllib multi.mtl\nv -1 -1 0\nv 1 -1 0\nv 1 1 0\nv -1 1 0\nusemtl a\nf 1 2 3\nusemtl b\nf 1 3 4\n")
    multi=b.loadModel(str(path/"multi.obj"),lit=False)
    face=capture(multi)
    try: multi.replaceMesh(d)
    except ValueError: pass
    else: raise AssertionError("topology-specific material ranges were retained")
    assert capture(multi)==face
    a.replaceMesh(multi,keepMaterial=False)
    assert capture(a)==face
    multi.replaceMesh(d,keepMaterial=False)
    assert center(multi)==(0,255,0)
    assert capture(a)==face
# The source can be unloaded after the swap because GPU resources are shared.
big.unload()
assert sum(r>128 for r in capture(small)[::4])>0
b.quit()
print("REPLACE_MESH_OK")
