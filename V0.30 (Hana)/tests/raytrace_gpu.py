"""Desktop native GPU shader backend: compare CPU pixels, state, and limits."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from raytrace_image import pixel

def verify(b):
    b.startOffscreen(65,65,driver="offscreen" if sys.platform.startswith("linux") else None)
    try:
        b.setFPS(0);b.setPhysicsAuto(False)
        b.camera.pos(0,0,0);b.camera.yaw(0);b.camera.pitch(0);b.camera.fov(60)
        b.windowColor((0,0,0))
        red=b.loadModel("plane",pos=(0,0,-6),scale=(6,6,1),color=(255,0,0))
        blocker=b.loadModel("plane",pos=(1,0,-5),scale=(.5,.5,1),color=(0,255,0),lit=False)
        def trace(models,**kw):
            return b.raytraceImage(models,65,65,backend="gpu",**kw)
        def compare(models,xy=None,**kw):
            cpu=b.raytraceImage(models,65,65,**kw)
            gpu=trace(models,**kw)
            x,y=xy or (32,32)
            assert all(abs(a-c)<=1 for a,c in zip(pixel(cpu,x,y),pixel(gpu,x,y))), (pixel(cpu,x,y),pixel(gpu,x,y))
            return pixel(gpu,x,y)
        kw=dict(lightDirection=(1,0,1),ambient=.2)
        assert compare([red],**kw)==(195,0,0,255)
        assert compare([red,blocker],**kw)==(51,0,0,255)
        assert compare([red,blocker],shadows=False,**kw)==(195,0,0,255)
        blocker.castShadow(False)
        assert compare([red,blocker],**kw)==(195,0,0,255)
        mirror=b.loadModel("plane",pos=(0,0,-4),scale=4,color=(255,0,0),lit=False)
        behind=b.loadModel("plane",pos=(0,0,2),scale=4,color=(0,255,0),lit=False)
        assert compare([mirror,behind],reflectivities=[1,0])==(0,255,0,255)
        assert compare([mirror,behind],reflectivities=[1,0],bounces=0)==(255,0,0,255)
        top=b.loadModel("plane",pos=(0,1,-4),scale=(1,1,1),color=(255,255,0),lit=False)
        assert compare([top],xy=(32,18),background=(0,0,123))==(255,255,0,255)
        assert compare([top],xy=(32,48),background=(0,0,123))==(0,0,123,255)
        # Check existing raster contents preserved and next draw works.
        red.render()
        before=b.captureFrame()
        trace([mirror,behind],reflectivities=[1,0])
        assert b.captureFrame()==before
        hud=b.loadHud("square",pos=(0,0),size=(65,65),color=(1,2,3),transparent=False)
        hud.render()
        assert pixel(b.captureFrame())==(1,2,3,255)
        cube=b.loadModel("cube",lit=False)
        image=b.createImage(*trace([mirror]))
        textured=b.loadModel("cube",texture=image,transparent=False)
        invalid=[lambda:trace([cube]*11),lambda:trace([mirror],samples=4),
                 lambda:trace([mirror],bounces=3),lambda:trace([textured]),
                 lambda:b.raytraceImage([mirror],513,65,backend="gpu"),
                 lambda:b.raytraceImage([cube]*10,512,512,backend="gpu"),
                 lambda:b.raytraceImage([mirror],65,65,backend="bad")]
        for fn in invalid:
            try:fn()
            except (ValueError,RuntimeError,TypeError):pass
            else:raise AssertionError("unsupported GPU ray trace accepted")
    finally:b.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre)
    print("RAYTRACE_GPU_NATIVE_OK")
