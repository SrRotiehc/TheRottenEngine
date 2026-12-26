"""Hidden SDL GL context and actual FBO rendering without display presentation."""
import os
from pathlib import Path
import sys

def fail(kind,f,*args,**kwargs):
    try:f(*args,**kwargs)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def pixel(frame,x,y):
    w,h,data=frame
    i=(y*w+x)*4
    return tuple(data[i:i+4])

def verify(e,call):
    assert not call(e.isOffscreen)
    env=os.environ.get("SDL_VIDEODRIVER")
    driver="offscreen" if sys.platform.startswith("linux") else None
    fail(ValueError,e.startOffscreen,0,32)
    fail(ValueError,e.startOffscreen,64,32,driver="dummy")
    call(e.startOffscreen,64,32,driver=driver)
    try:
        assert call(e.isOffscreen) and e.running()
        assert not call(e.windowVisible) and not e.windowFocused()
        assert e.resolution()==(64,32)
        assert os.environ.get("SDL_VIDEODRIVER")==env
        e.setFPS(0)
        e.setLighting(False)
        e.windowColor((12,34,56))
        frame=e.captureFrame()
        assert frame[:2]==(64,32)
        assert pixel(frame,20,10)==(12,34,56,255)
        e.flip()

        # Draw actual 3D geometry and HUD into the hidden context FBO.
        model=e.loadModel("cube",pos=(0,0,0),scale=2,color=(0,255,0),lit=False)
        e.camera.pos(0,0,5)
        model.render()
        hud=e.loadHud("square",pos=(0,0),size=(16,12),color=(255,0,0),transparent=False)
        hud.render()
        frame=e.captureFrame()
        assert pixel(frame,32,16)==(0,255,0,255)
        assert pixel(frame,5,5)==(255,0,0,255)
        assert pixel(frame,63,31)==(12,34,56,255)
        e.flip()
        assert e.running() and not e.windowVisible()

        # Existing offscreen targets work inside this non-presented context.
        target=e.createRenderTarget(16,16)
        tile=e.loadHud("square",pos=(0,0),size=(16,16),color=(0,0,255),transparent=False)
        target.capture(tile.render)
        e.loadHud(target,pos=(0,0),size=(16,16),transparent=False,smooth=False).render()
        assert pixel(e.captureFrame(),5,5)==(0,0,255,255)
        e.flip()

        # Keep a render target even when changing internal resolution.
        fail(ValueError,e.setResolution,0,0)
        e.setResolution(32,24)
        assert e.captureFrame()[:2]==(32,24)
        e.flip()

        for operation in (e.windowShow,e.windowFocus,e.windowMaximize,e.windowRestore,e.toggleFullscreen):
            fail(RuntimeError,operation)
        fail(RuntimeError,e.windowMode,"borderless")
        fail(RuntimeError,e.createWindow,32,32,"Not allowed")
        for mouse in (e.setMouseCap,e.setMouseGrab,e.setMouseLock):
            fail(RuntimeError,mouse,True)
            mouse(False)
        assert not e.mouseCap() and not e.mouseGrab() and not e.mouseLock()
        assert not e.keyDown("a") and not e.keyPressed("a")
        assert not e.mouseBTDown("left") and not e.mouseBTPressed("left")
        assert e.mousePosXY()==(0,0) and e.mousePos()==(0,0)
        assert not e.windowVisible()
    finally:
        e.quit()
    assert not e.isOffscreen()
    assert os.environ.get("SDL_VIDEODRIVER")==env

    # Hidden native-driver mode remains available without forcing a driver.
    e.startOffscreen(48,32)
    try:
        assert e.isOffscreen() and not e.windowVisible()
        assert e.captureFrame()[:2]==(48,32)
        e.flip()
    finally:
        e.quit()

    # Existing visible start remains unchanged after offscreen quit.
    e.start(64,32)
    try:
        assert not e.isOffscreen()
        assert e.windowVisible()
    finally:
        e.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("HEADLESS_OK")
