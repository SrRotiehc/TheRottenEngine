"""Hana live ray textures. Use --backend rtx to require NVIDIA RTX."""
import argparse
import math
import time

import tre


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend",choices=("auto","gpu","vulkan","rtx"),default="auto")
    parser.add_argument("--width",type=int,help="Ray width in pixels (default: follow the window)")
    parser.add_argument("--height",type=int,help="Ray height in pixels (default: follow the window)")
    parser.add_argument("--fullscreen",action="store_true",help="Start in desktop fullscreen")
    parser.add_argument("--frames",type=int,default=0)
    args=parser.parse_args()
    if any(n is not None and n<1 for n in (args.width,args.height)):
        parser.error("Ray dimensions must be positive")
    tre.start(960,540,"TRE | Live rays",True)
    try:
        if args.fullscreen:
            tre.windowMode("fullscreen")
        tre.setFPS(0)
        sky=(18,29,48)
        pane=tre.loadModel("plane",pos=(-.55,0,1),scale=(1.45,2.5,1),
                           transparent=True,lit=False,color=(60,188,230))
        pane.opacity(.36)
        ball=tre.loadSphere(radius=.88,segments=32,rings=16,color=(255,125,56))
        ground=tre.loadModel("cube",pos=(0,-1.1,0),scale=(10,.2,10),color=(175,182,196))
        scene=tre.createRayScene([pane,ball,ground],reflectivities=[.08,.12,.42])
        title=None
        width,height=args.width,args.height
        frames=0
        start=time.perf_counter()
        while tre.running() and not tre.keyPressed("Escape"):
            t=time.perf_counter()-start
            tre.camera.pos(math.sin(.8*t)*1.2,.3,4.6)
            if tre.keyPressed("1"):
                width,height=None,None
            if tre.keyPressed("2"):
                width,height=640,None
            if tre.keyPressed("3"):
                width,height=1280,None
            # Keep only the dimensions. TRE can reuse the texture next frame.
            rw,rh=scene.renderTexture(width,height,present=True,backend=args.backend,
                                      background=sky,lightDirection=(.8,1,.6),ambient=.18).size()
            vw,vh=tre.resolution()
            label=f"TRE | {scene.backend} | {scene.device} | Rays {rw} x {rh} | View {vw} x {vh}"
            if label!=title:
                print(label,flush=True)
                tre.windowTitle(label)
                title=label
            tre.flip()
            frames+=1
            if args.frames and frames>=args.frames:
                break
    finally:
        tre.quit()


if __name__ == "__main__":
    main()
