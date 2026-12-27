"""Bounded ray-marched cloud: partial depth cuts, camera inside, target and restart."""
import ctypes
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
def pixel(x,y,h=96):
    p=(ctypes.c_ubyte*4)()
    gl.glReadPixels(x,h-1-y,1,1,0x1908,0x1401,p)
    assert gl.glGetError()==0
    return tuple(p[:3])

def red():
    return pixel(64,48)[0]

def cloud(**kwargs):
    b.renderVolume((0,0,0),size=(4,4,4),color=(255,0,0),noise=0,**kwargs)

b.start(128,96)
b.setFPS(0)
b.windowColor((0,0,0))
b.setLighting(False)
cloud(density=.2)
b.renderScene()
low=red()
assert 35<low<160,low
assert pixel(0,0)==(0,0,0)
b.flip()
cloud(density=2)
b.renderScene()
high=red()
assert high>low+45,(low,high)
b.flip()
# Geometry *inside* the volume only blocks the part behind its depth, not
# the entire medium. A nearer black occluder blocks it all.
block=b.loadModel("cube",pos=(0,0,1),scale=(1,1,.25),lit=False)
block.color((0,0,0));block.render()
cloud(density=2)
b.renderScene()
partial=red()
assert 0<partial<high-15,(partial,high)
b.flip()
block.pos((0,0,2.5));block.render()
cloud(density=2)
b.renderScene()
assert red()<=2,red()
b.flip()
block.pos((0,0,-3));block.render()
cloud(density=2)
b.renderScene()
assert abs(red()-high)<=3,(red(),high)
b.flip()
# Camera inside envelope: clip from camera near plane, not a front face.
b.camera.pos(0,0,0)
cloud(density=2)
b.renderScene()
assert red()>80,red()
b.flip()
b.camera.pos(0,0,5)
# A real depth-dependent density noise field changes when translated.
b.renderVolume((0,0,0),density=.6,noise=1,offset=(0,0,0))
b.renderScene()
a=[pixel(x,y) for x,y in ((48,32),(64,48),(80,64))]
b.flip()
b.renderVolume((0,0,0),density=.6,noise=1,offset=(3,2,1))
b.renderScene()
z=[pixel(x,y) for x,y in ((48,32),(64,48),(80,64))]
assert a!=z,(a,z)
b.flip()
# Log-depth path uses exactly the same decoding as ordinary geometry.
b.setRenderDepth(20000)
block.pos((0,0,2.5));block.render()
cloud(density=2);b.renderScene()
assert red()<=2,red()
b.flip()
b.setRenderDepth()
# Explicit-resolution and offscreen scene FBOs use the same depth-copy path.
b.setResolution(128,96)
cloud(density=2);b.renderScene();assert red()>80
b.flip()
target=b.createRenderTarget(64,48)
target.capture(lambda:cloud(density=2))
screen=b.loadHud(target,size=(64,48))
screen.render();b.renderScene()
assert pixel(32,24)[0]>80
b.flip()
try:target.capture(lambda:cloud(density=2),transparent=True)
except ValueError:pass
else:raise AssertionError("3D medium accepted in transparent HUD capture")
for args,kwargs in (((0,0,0),{"steps":129}),((0,0,0),{"size":(0,1,1)}),
                   ((float("inf"),0,0),{}),((0,0,0),{"density":-1}),
                   ((0,0,0),{"offset":(1e6,0,0)})):
    try:b.renderVolume(args,**kwargs)
    except ValueError:pass
    else:raise AssertionError("invalid volume accepted")
blank=b.loadHud("square",size=(128,96),color=(0,0,0));blank.render()
cloud(density=0);b.renderScene();assert red()==0
b.quit()
b.start(128,96)
cloud(density=2);b.renderScene();assert red()>80
b.quit()
print("volumetric cloud passed")
