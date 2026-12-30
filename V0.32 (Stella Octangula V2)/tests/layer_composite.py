"""GPU source-over between complete layers, alpha masks and snapshot lifetime."""
from pathlib import Path
import math
import sys

def verify(b, call=lambda fn,*a,**kw:fn(*a,**kw)):
    b.start(96,64)
    b.setResolution(96,64)
    b.setFPS(0)
    b.windowColor((0,0,0))
    try:
        target=b.createRenderTarget(96,64)
        back=b.createRenderTarget(96,64)
        front=b.createRenderTarget(96,64)
        mask=b.createRenderTarget(96,64)
        red=b.loadHud("square",size=(96,64),color=(255,0,0),smooth=False)
        blue=b.loadHud("square",size=(96,64),color=(0,0,255),smooth=False)
        white=b.loadHud("square",size=(48,64),color=(255,255,255),smooth=False)
        back.capture(red.render,transparent=True)
        front.capture(blue.render,transparent=True)
        mask.capture(white.render,transparent=True)
        output=b.loadHud(target,size=(96,64),smooth=False)
        alpha=b.loadHud("square",size=(96,64),color=(255,255,255),smooth=False)
        alpha.mask(target)
        def pixels(hud=output):
            hud.render()
            w,h,rgba=b.captureFrame()
            assert (w,h)==(96,64)
            result=[]
            for x,y in ((24,32),(72,32)):
                i=(y*w+x)*4
                result.append(tuple(rgba[i:i+3]))
            b.flip()
            return result
        def near(got,expected):
            assert max(abs(x-y) for a,d in zip(got,expected) for x,y in zip(a,d))<=3,(got,expected)
        def compose(*a,**kw):
            return call(target.composite,*a,**kw)
        target.camera().pos(3,4,5)
        compose([back,front],opacities=[.5,.5],masks=[None,mask])
        assert target.camera().pos()==(3,4,5)
        near(pixels(),[(64,0,128),(128,0,0)])
        near(pixels(alpha),[(191,191,191),(128,128,128)])
        compose([back,front],opacities=[.5,.5],masks=[None,mask],invert=[False,True])
        near(pixels(),[(128,0,0),(64,0,128)])
        # Use a caller-created grayscale texture as a luminance mask.
        light=b.createImage(2,1,bytes((0,0,0,255,255,255,255,255)))
        compose([back,front],opacities=[.5,.5],masks=[None,light],mode="luminance")
        near(pixels(),[(128,0,0),(64,0,128)])
        # Snapshot the previous output even if the destination is itself a layer.
        compose([target],opacities=[.5])
        near(pixels(),[(64,0,0),(32,0,64)])
        near(pixels(alpha),[(64,64,64),(96,96,96)])
        # Invalid input is rejected before changing the completed texture.
        for args,kwargs in [
            ([back,front],{"opacities":[1]}),
            ([back],{"opacities":[float("nan")]}),
            ([back],{"masks":[42]}),
            ([back],{"invert":[True]}),
            ([back],{"mode":"unknown"}),
            ([None],{}),
        ]:
            try: compose(args,**kwargs)
            except (ValueError,TypeError): pass
            else: raise AssertionError((args,kwargs))
        near(pixels(),[(64,0,0),(32,0,64)])
        try:
            mask.capture(lambda:compose([back]),transparent=True)
        except RuntimeError: pass
        else: raise AssertionError("nested composite accepted")
        near(pixels(),[(64,0,0),(32,0,64)])
        # Existing queued window draws must preserve the old completed frame,
        # while a previously loaded HUD follows the newly published target.
        output.render()
        compose([front])
        w,h,rgba=b.captureFrame()
        i=(32*w+24)*4
        near([tuple(rgba[i:i+3])],[(64,0,0)])
        b.flip()
        near(pixels(),[(0,0,255),(0,0,255)])
        # Composition output remains valid after source unload/recapture.
        front.unload();back.unload();mask.unload();light.unload()
        near(pixels(),[(0,0,255),(0,0,255)])
        compose([])
        near(pixels(),[(0,0,0),(0,0,0)])
        near(pixels(alpha),[(0,0,0),(0,0,0)])
    finally:
        b.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("LAYER_COMPOSITE_OK")
