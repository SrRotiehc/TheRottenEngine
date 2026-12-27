"""Genuine CPU triangle ray-traced pixels, reflections and graphics integration."""
from pathlib import Path
import sys
import tempfile

def pixel(image,x=None,y=None):
    w,h,data=image
    x=w//2 if x is None else x;y=h//2 if y is None else y
    i=(y*w+x)*4
    return tuple(data[i:i+4])

def verify(b,call=lambda fn,*a,**kw:fn(*a,**kw)):
    # Hidden FBO context: the CPU renderer reads real loaded model geometry,
    # but no presented window or raster drawing is needed.
    b.startOffscreen(65,65,driver="offscreen" if sys.platform.startswith("linux") else None)
    try:
        b.setFPS(0)
        b.setPhysicsAuto(False)
        b.camera.pos(0,0,0)
        b.camera.yaw(0);b.camera.pitch(0);b.camera.fov(60)
        b.windowColor((0,0,0))
        def trace(models,**kwargs):
            return call(b.raytraceImage,models,65,65,**kwargs)
        red=b.loadModel("plane",pos=(0,0,-6),scale=(6,6,1),color=(255,0,0))
        blocker=b.loadModel("plane",pos=(1,0,-5),scale=(.5,.5,1),color=(0,255,0),lit=False)
        lit=trace([red],lightDirection=(1,0,1),ambient=.2)
        assert pixel(lit)==(195,0,0,255),pixel(lit)
        shaded=trace([red,blocker],lightDirection=(1,0,1),ambient=.2)
        assert pixel(shaded)==(51,0,0,255),pixel(shaded)
        assert pixel(trace([red,blocker],lightDirection=(1,0,1),ambient=.2,shadows=False))==pixel(lit)
        blocker.castShadow(False)
        assert pixel(trace([red,blocker],lightDirection=(1,0,1),ambient=.2))==pixel(lit)
        blocker.castShadow(True)
        blocker.pos(2,0,-5)
        assert pixel(trace([red,blocker],lightDirection=(1,0,1),ambient=.2))==pixel(lit)
        # True triangle silhouette: an AABB would incorrectly cover these corners.
        triangle=b.loadModel("triangle",pos=(0,0,-4),scale=3,color=(255,255,0),lit=False)
        shape=trace([triangle],background=(0,0,123))
        assert pixel(shape)==(255,255,0,255)
        assert pixel(shape,17,18)==(0,0,123,255)
        triangle.rotation(0,0,180)
        assert pixel(trace([triangle],background=(0,0,123)),17,18)==(255,255,0,255)
        triangle.pos(20,0,-4)
        assert pixel(trace([triangle],background=(0,0,123)))==(0,0,123,255)
        # Reflect a model behind the camera; no raster or collider query can
        # show this green plane directly in the primary forward view.
        mirror=b.loadModel("plane",pos=(0,0,-4),scale=4,color=(255,0,0),lit=False)
        behind=b.loadModel("plane",pos=(0,0,2),scale=4,color=(0,255,0),lit=False)
        reflected=trace([mirror,behind],reflectivities=[1,0])
        assert pixel(reflected)==(0,255,0,255),pixel(reflected)
        assert pixel(trace([mirror,behind],reflectivities=[1,0],bounces=0))==(255,0,0,255)
        # Actual camera orientation and clipping.
        b.setRenderDepth(3)
        assert pixel(trace([mirror,behind],background=(2,3,4)))==(2,3,4,255)
        b.setRenderDepth()
        b.camera.yaw(180)
        assert pixel(trace([behind]))==(0,255,0,255)
        b.camera.yaw(0)
        # Camera-relative double precision survives far-origin rebase.
        offset=2.**40
        b.camera.pos(offset,offset,offset)
        mirror.pos(offset,offset,offset-4)
        behind.pos(offset,offset,offset+2)
        assert trace([mirror,behind],reflectivities=[1,0])==reflected
        b.rebaseOrigin((offset,offset,offset))
        sampled=trace([mirror,behind],reflectivities=[1,0],samples=4)
        assert sampled==trace([mirror,behind],reflectivities=[1,0],samples=4)
        assert pixel(sampled)==(0,255,0,255)
        # No raster frame was drawn or advanced by tracing. The output can
        # then be displayed through a regular TextureSource and PNG export.
        assert pixel(b.captureFrame())==(0,0,0,255)
        image=b.createImage(*reflected)
        hud=b.loadHud(image,size=(65,65),smooth=False,transparent=False)
        hud.render()
        assert pixel(b.captureFrame())==(0,255,0,255)
        b.flip()
        with tempfile.TemporaryDirectory() as directory:
            output=Path(directory)/"ray.png"
            b.saveImage(str(output),*reflected)
            assert output.read_bytes()[:8]==b"\x89PNG\r\n\x1a\n"
        textured=b.loadModel("cube",texture=image,transparent=False)
        invalid=[
            lambda:trace([textured]),
            lambda:trace([mirror],reflectivities=[.5,.5]),
            lambda:trace([mirror],reflectivities=[float("nan")]),
            lambda:trace([mirror],samples=3),
            lambda:trace([mirror],bounces=4),
            lambda:trace([mirror],lightDirection=(0,0,0)),
            lambda:b.raytraceImage([mirror],2048,2048),
        ]
        for fn in invalid:
            try:fn()
            except (ValueError,RuntimeError,TypeError):pass
            else:raise AssertionError("unsupported ray render was accepted")
        b.camera.pos(0,0,0)
        mirror.unload()
        try:trace([mirror])
        except RuntimeError:pass
        else:raise AssertionError("unloaded mesh accepted")
    finally:
        b.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("RAYTRACE_IMAGE_OK")
