"""Original tiny maze-free movement demo for the cooperative TRE web loop."""
import tre as be
be.start(320,240,"TRE web demo")
be.setResolution(320,240)
be.setFPS(0)
be.setLighting(False)
be.camera.pos(0,0,6)
be.windowColor((25,45,65))
player=be.loadModel("cube",scale=.9,color=(255,205,50),lit=False)
marker=be.loadHud("assets/marker.png",(4,4),(28,28),smooth=False)
position=0.0

def frame():
    global position
    if not be.running():return False
    if be.keyDown("d"):position=min(1.8,position+2.5*be.deltaTime())
    if be.keyDown("a"):position=max(-1.8,position-2.5*be.deltaTime())
    player.pos(position,0,0)
    player.rotate(y=30*be.deltaTime())
    player.render()
    marker.render()
    be.flip()
    return True
