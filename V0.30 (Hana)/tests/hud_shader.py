"""Real GLSL HUD material, param/layer snapshots and target/window lifetime."""
import ctypes
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as b

gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
shader="""vec4 hudColor(vec4 color, vec2 uv, vec4 params) {
    return vec4(mix(color.rgb, params.rgb, step(0.5, uv.x)),color.a * params.a);
}"""
blue="""vec4 hudColor(vec4 color, vec2 uv, vec4 params) {
    return vec4(0,0,1,color.a);
}"""
def near(x,y,expected,height=96):
    value=(ctypes.c_ubyte*4)()
    gl.glReadPixels(x,height-1-y,1,1,0x1908,0x1401,value)
    assert gl.glGetError()==0
    assert max(abs(a-d) for a,d in zip(value[:3],expected))<=3,(tuple(value),expected)
b.start(128,96)
b.setFPS(0)
b.windowColor((0,0,0))
h=b.loadHud("square",size=(64,48),color=(255,0,0),smooth=False)
h.shader(shader,(0,1,0,.5))
h.render()
b.renderScene()
near(8,24,(128,0,0));near(56,24,(0,128,0))
b.flip()
# Compile and parameter errors must leave the previous material active.
for code,params in (("vec4 hudColor(vec4 color, vec2 uv, vec4 params){ broken! }",(0,0,0,1)),
                    (shader,(1,0,0,float("nan"))),(shader,(0,0,0,1e8)),
                    ("",(0,0,0,1))):
    try:h.shader(code,params)
    except (ValueError,RuntimeError) as e:
        assert str(e)
    else:raise AssertionError("invalid shader accepted")
h.render();b.renderScene()
near(56,24,(0,128,0));b.flip()
# Each queued batch/layer owns its exact shader and parameters, not a
# reference to mutable Hud state. Changing source and clearing mid-frame
# cannot invalidate an already submitted command.
b.setHudBatching(True)
h.pos((0,0));h.render()
h.shader(shader,(1,1,0,1))
h.pos((64,0));h.render()
h.layer("overlay")
h.shader(blue)
h.pos((0,48));h.render()
h.shader(None)
h.pos((64,48));h.render()
b.renderScene()
near(56,24,(0,128,0));near(120,24,(255,255,0))
near(56,72,(0,0,255));near(120,72,(255,0,0))
b.flip()
b.setHudBatching(False)
# The shader can alter an object's alpha; the mask always multiplies the
# final alpha. Both work in a transparent target and independently of crop.
target=b.createRenderTarget(64,48)
mask=b.createRenderTarget(64,48)
half=b.loadHud("square",size=(32,48),opacity=.5)
mask.capture(half.render,transparent=True)
h.layer("auto");h.pos((0,0));h.shader(blue);h.mask(mask)
target.capture(h.render,transparent=True)
image=b.loadHud(target,size=(64,48),smooth=False)
image.render();b.renderScene()
near(8,24,(0,0,128));near(56,24,(0,0,0));b.flip()
h.mask(None)
# Source rect does not warp local shader coordinates. The input image is
# still cropped by normal HUD semantics.
h.color((255,255,255));h.texture(target);h.region(0,0,.5,1)
h.shader(shader,(0,1,0,1));h.opacity(1)
h.render();b.renderScene();near(8,24,(0,0,128));near(56,24,(0,128,0));b.flip()
# Programs share the engine's context across windows.
primary=b.currentWindow()
second=b.createWindow(128,96,"HUD shader")
b.useWindow(second)
b.windowColor((0,0,0))
h.shader(blue);h.mask(None);h.render()
b.renderScene();near(8,24,(0,0,128))
b.closeWindow(second)
assert b.currentWindow()==primary
h.shader(None)
b.quit()
# Existing Python objects must not retain stale GL program ids across restart.
b.start(128,96)
fresh=b.loadHud("square",size=(64,48),color=(255,0,0))
fresh.shader(blue);fresh.render();b.renderScene();near(8,24,(0,0,255))
b.quit()
print("HUD shader passed")
