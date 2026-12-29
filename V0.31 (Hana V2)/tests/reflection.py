"""Planar reflection is a geometrically mirrored view, not a flat tint."""
import math
from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"Compilations"))
import tre as be


def verify(b=be,call=lambda f,*args,**kw:f(*args,**kw)):
    b.start(160,120,"TRE reflections")
    b.setResolution(160,120)
    try:
        b.setFPS(0)
        b.setLighting(False)
        main=b.camera
        main.resetEffects()
        main.pos(0,0,5)
        main.rotate(0,0,free=False)
        main.yaw(0)
        main.pitch(0)
        main.fov(60)
        target=b.createRenderTarget(160,120)
        # Reflection captures must not overwrite the target's ordinary camera.
        handle=target.camera()
        handle.pos(100,20,30)
        handle.fov(45)
        red=b.loadModel("cube",pos=(2,0,2),color=(255,0,0),lit=False,scale=1)
        green=b.loadModel("cube",pos=(-2,0,2),color=(0,255,0),lit=False,scale=1)
        monitor=b.loadHud(target,pos=(0,0),size=(160,120),transparent=False,smooth=False)
        def draw():
            assert main.pos()==(0,0,-5)
            assert main.fov()==60
            assert all(abs(a-b)<1e-5 for a,b in zip(main.axes()[2],(0,0,1)))
            red.render()
            green.render()
            try:target.captureReflection((0,0,0),(0,0,1),lambda:None)
            except RuntimeError:pass
            else:raise AssertionError("recursive capture allowed")
        def checkPixels():
            monitor.render()
            w,h,bytes_=b.captureFrame()
            def pixel(x,y):return tuple(bytes_[(y*w+x)*4:(y*w+x)*4+3])
            assert pixel(50,60)==(0,255,0),pixel(50,60)
            assert pixel(110,60)==(255,0,0),pixel(110,60)
            b.flip()
        call(target.captureReflection,(0,0,0),(0,0,8),draw)
        checkPixels()
        assert main.pos()==(0,0,5) and main.fov()==60
        assert handle.pos()==(100,20,30) and handle.fov()==45
        def abort():
            main.pos(0,50,0)
            raise LookupError("intentional abort")
        try:target.captureReflection((0,0,0),(0,0,1),abort)
        except LookupError:pass
        else:raise AssertionError("reflection callback exception lost")
        assert main.pos()==(0,0,5)
        checkPixels()
        # Non-axis-aligned mirror + rotated/rolled camera: reflect actual axes.
        main.pos(2,3,7)
        main.rotate(25,15,35,free=True)
        main.fov(73)
        origin=(1,-1,2)
        normal=(1,2,3)
        unit=tuple(x/math.sqrt(14) for x in normal)
        def reflect(v):
            d=sum(a*b for a,b in zip(v,unit))
            return tuple(a-2*d*b for a,b in zip(v,unit))
        original=main.pos()
        expected=tuple(a+b for a,b in zip(origin,reflect(tuple(a-b for a,b in zip(original,origin)))))
        axes=main.axes()
        expected_axes=(tuple(-x for x in reflect(axes[0])),reflect(axes[1]),reflect(axes[2]))
        def oblique():
            assert all(math.isclose(a,b,abs_tol=1e-6) for a,b in zip(main.pos(),expected))
            assert main.fov()==73
            for actual,wanted in zip(main.axes(),expected_axes):
                assert all(math.isclose(a,b,abs_tol=2e-5) for a,b in zip(actual,wanted)),(actual,wanted)
        target.captureReflection(origin,normal,oblique)
        assert main.pos()==original and main.fov()==73
        for point,normal in ((origin,(0,0,0)),(original,(0,0,1)),((float("nan"),0,0),(1,0,0))):
            try:target.captureReflection(point,normal,lambda:None)
            except ValueError:pass
            else:raise AssertionError("invalid reflection plane accepted")
        # Independent normal capture is still usable after mirrored views.
        target.capture(lambda:None,background=(10,20,30))
        assert handle.pos()==(100,20,30)
    finally:
        b.quit()
    print("REFLECTION_OK")


if __name__=="__main__":
    verify()
