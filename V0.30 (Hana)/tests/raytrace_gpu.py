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
        glass=b.loadModel("plane",pos=(0,0,-2),scale=3,color=(255,0,0),transparent=True,lit=False)
        glass.opacity(.5)
        blue=b.loadModel("plane",pos=(0,0,-4),scale=6,color=(0,0,255),lit=False)
        assert compare([glass,blue]) in ((128,0,128,255),(127,0,127,255))
        glass.opacity(0)
        assert compare([glass,blue])==(0,0,255,255)
        glass.opacity(.5)
        scene=b.createRayScene([blue,glass])
        glass.pos(12,0,-2)
        img=scene.render(65,65,backend="gpu")
        assert 127<=pixel(img)[0]<=128 and scene.backend=="gpu" and scene.device
        assert scene.renderTexture(640,360).size()==(640,360)
        assert scene.backend in ("rtx","gpu","vulkan")
        sphere=b.loadSphere(pos=(0,0,-4),radius=1,segments=32,rings=16,lit=False,color=(55,155,99))
        large=b.createRayScene([sphere])
        assert pixel(large.render(97,65,backend="gpu"),48,32)==(55,155,99,255)
        b.camera.pos(10,0,0)
        assert pixel(large.render(97,65,backend="gpu"),48,32)==(0,0,0,255)
        b.camera.pos(0,0,0)
        blocker.castShadow(True)
        blocker.opacity(.5)
        assert compare([red,blocker],**kw)[0] in (123,124)
        try:
            scene.renderTexture(16,16,backend="rtx")
        except RuntimeError:
            pass
        else:
            assert scene.backend=="rtx" and "RTX" in scene.device
        cube=b.loadModel("cube",lit=False)
        image=b.createImage(*trace([mirror]))
        textured=b.loadModel("cube",texture=image,transparent=False)
        assert trace([cube]*11)[:2]==(65,65)
        invalid=[lambda:trace([mirror],samples=4),
                 lambda:trace([mirror],bounces=3),lambda:trace([textured]),
                 lambda:b.raytraceImage([mirror],2049,65,backend="gpu"),
                 lambda:b.raytraceImage([cube]*513,16,16,backend="gpu"),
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
