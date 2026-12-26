"""Persistent camera controls are independent of the active window/capture."""
import gc
from pathlib import Path
import sys

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"Compilations"))
import tre as be


def verify(b=be,call=lambda f,*args,**kwargs:f(*args,**kwargs)):
    b.start(192,128,"TRE render cameras")
    b.setResolution(192,128)
    try:
        b.setFPS(0)
        b.setLighting(False)
        b.camera.pos(0,0,5)
        b.camera.rotate(0,0,free=False)
        b.camera.yaw(0)
        b.camera.pitch(0)
        b.camera.fov(60)
        b.camera.resetEffects()
        a=b.createRenderTarget(96,64)
        btarget=b.createRenderTarget(96,64)
        ca=call(a.camera)
        cb=call(btarget.camera)
        call(ca.pos,10,0,5)
        call(cb.pos,(0,0,5))
        assert ca.pos()==(10,0,5) and cb.pos()==b.camera.pos()==(0,0,5)
        call(ca.rotation,90,120,30,free=True)
        assert ca.rotation()==(90,120,30)
        call(ca.rotate,0,0,15,free=True)
        assert ca.rotation()==(90,120,45)
        ca.rotation(0,270,free=False)
        assert ca.rotation()==(0,271,0)
        assert cb.rotation()==(0,0,0)
        call(ca.fov,45)
        assert ca.fov()==45 and cb.fov()==60 and b.camera.fov()==60
        # Setter and getters use existing camera conventions/validation.
        for invalid in (lambda: ca.fov(180),lambda:ca.pos(float("nan"),0,0),
                        lambda:ca.rotation(0,0,10),lambda:ca.rotate(0,float("inf"))):
            try:invalid()
            except ValueError:pass
            else:raise AssertionError("invalid RenderCamera control accepted")
        ca.rotation(0,0,0)
        ca.fov(60)
        green=b.loadModel("cube",pos=(10,0,0),color=(0,255,0),lit=False,scale=2)
        red=b.loadModel("cube",pos=(0,0,0),color=(255,0,0),lit=False,scale=2)
        def first():
            assert b.camera.pos()==(10,0,5) and b.camera.fov()==60
            for invalid in (lambda:ca.pos(),lambda:cb.pos(1,2,3),lambda:a.camera()):
                try:invalid()
                except RuntimeError:pass
                else:raise AssertionError("persistent handle was accessible inside capture")
            b.camera.filter("invert")
            green.render()
        a.capture(first)
        assert b.camera.pos()==(0,0,5) and b.camera.filter()=="none"
        def second():
            assert b.camera.pos()==(0,0,5) and b.camera.filter()=="none"
            red.render()
        btarget.capture(second)
        assert ca.pos()==(10,0,5)
        left=b.loadHud(a,pos=(0,0),size=(96,64),smooth=False)
        right=b.loadHud(btarget,pos=(96,0),size=(96,64),smooth=False)
        def checkPixels():
            left.render()
            right.render()
            w,h,rgba=b.captureFrame()
            def px(x,y):return tuple(rgba[(y*w+x)*4:(y*w+x)*4+3])
            assert px(48,32)==(255,0,255),px(48,32) # green inverted to magenta
            assert px(144,32)==(255,0,0),px(144,32)
            b.flip()
        checkPixels()
        def abort():
            assert b.camera.filter()=="invert"
            b.camera.pos(50,0,0)
            b.camera.fov(30)
            b.camera.filter("warm")
            raise LookupError("intentional failure")
        try:a.capture(abort)
        except LookupError:pass
        else:raise AssertionError("capture exception lost")
        assert ca.pos()==(10,0,5) and ca.fov()==60 and b.camera.pos()==(0,0,5)
        checkPixels() # previous published images survived failure
        def again():
            assert b.camera.filter()=="invert"
            green.render()
        a.capture(again)
        a.resize(48,32)
        assert ca.pos()==(10,0,5)
        def rejects(fn):
            try:fn()
            except RuntimeError:pass
            else:raise AssertionError("expired camera handle was usable")
        a.unload()
        rejects(ca.pos)
        # Weak camera handles do not prolong otherwise unreferenced targets.
        transient=b.createRenderTarget(8,8)
        orphan=transient.camera()
        del transient
        gc.collect()
        rejects(orphan.pos)
        btarget.unload()
        rejects(cb.fov)
    finally:
        b.quit()
    print("RENDER_CAMERA_OK")


if __name__=="__main__":
    verify()
