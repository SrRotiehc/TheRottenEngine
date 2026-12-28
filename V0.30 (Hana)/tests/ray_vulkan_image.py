"""Run with a ray-query capable Vulkan ICD and the packaged desktop extension."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre

tre.startOffscreen(128,96,driver="offscreen")
try:
    tre.camera.pos(0,0,0)
    pane=tre.loadModel("plane",pos=(0,1,-4),scale=(1,1,1),color=(255,0,0),lit=False,transparent=True)
    pane.opacity(.5)
    scene=tre.createRayScene([pane])
    opts=dict(background=(0,0,255),backend="vulkan")
    cpu=scene.render(128,96,background=(0,0,255))[2]
    gpu=scene.render(128,96,**opts)[2]
    assert scene.backend in ("vulkan","rtx")
    frame=scene.renderTexture(128,96,**opts)
    tre.loadHud(frame,size=(128,96),smooth=False,transparent=False).render()
    actual=tre.captureFrame()[2]
    for y in (28,68):
        i=4*(y*128+64)
        for image in (gpu,actual):
            assert all(abs(a-b)<=1 for a,b in zip(cpu[i:i+4],image[i:i+4])),(y,cpu[i:i+4],image[i:i+4])
    assert actual[4*(28*128+64)]>120 and actual[4*(68*128+64)]==0
    tre.flip()
    tre.setResolution(237,137)
    assert scene.renderTexture(present=True,**opts).size()==(237,137)
    native=tre.captureFrame()[2]
    tre.flip()
    # Keep the view projection and coverage when the sample grid is square.
    scene.renderTexture(99,99,present=True,**opts)
    scaled=tre.captureFrame()[2]
    widths=[]
    for data in (native,scaled):
        for x,y in ((0,0),(236,0),(0,136),(236,136),(118,96)):
            p=4*(237*y+x)
            assert data[p:p+4]==bytes((0,0,255,255))
        assert data[4*(40*237+118)]>120
        widths.append(sum(data[4*(40*237+x)]>60 for x in range(237)))
    assert abs(widths[0]-widths[1])<=4,widths
    print("TRE_VK_TEXTURE_OK",scene.backend,scene.device)
finally:
    tre.quit()

sys.path.insert(0,str(Path(__file__).resolve().parent))
import ray_lighting
ray_lighting.verify(tre,"vulkan")
import ray_global
ray_global.verify(tre,"vulkan")
