"""Hana live ray textures. Use --backend rtx to require NVIDIA RTX."""
import argparse
import math
import time

import tre


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend",choices=("auto","gpu","vulkan","rtx"),default="auto")
    parser.add_argument("--width",type=int,default=640)
    parser.add_argument("--frames",type=int,default=0)
    args=parser.parse_args()
    width,height=args.width,max(1,round(args.width*9/16))
    tre.start(960,540,"TRE | Live rays")
    try:
        tre.setFPS(0)
        sky=(18,29,48)
        pane=tre.loadModel("plane",pos=(-.55,0,1),scale=(1.45,2.5,1),
                           transparent=True,lit=False,color=(60,188,230))
        pane.opacity(.36)
        ball=tre.loadSphere(radius=.88,segments=32,rings=16,color=(255,125,56))
        ground=tre.loadModel("cube",pos=(0,-1.1,0),scale=(10,.2,10),color=(175,182,196))
        scene=tre.createRayScene([pane,ball,ground],reflectivities=[.08,.12,.42])
        hud=None
        frames=0
        start=time.perf_counter()
        while tre.running() and not tre.keyPressed("Escape"):
            t=time.perf_counter()-start
            tre.camera.pos(math.sin(.8*t)*1.2,.3,4.6)
            image=scene.renderTexture(width,height,backend=args.backend,background=sky,
                                      lightDirection=(.8,1,.6),ambient=.18)
            if hud is None:
                hud=tre.loadHud(image,pos=(0,0),size=tre.resolution(),transparent=False)
                print(scene.backend,scene.device,flush=True)
                tre.windowTitle(f"TRE | {scene.backend} | {scene.device} | {width} x {height}")
            else:
                hud.texture(image)
            hud.render()
            tre.flip()
            frames+=1
            if args.frames and frames>=args.frames:
                break
    finally:
        tre.quit()


if __name__ == "__main__":
    main()
