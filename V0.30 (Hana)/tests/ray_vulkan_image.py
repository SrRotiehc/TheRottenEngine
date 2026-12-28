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
    print("TRE_VK_TEXTURE_OK",scene.backend,scene.device)
finally:
    tre.quit()
