"""Use headphones. W/S approach or retreat, A/D turn, Space pauses, R resets."""
import math
from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "TRE | W/S distance   A/D turn   Space pause   R reset   Esc exit")
be.windowColor((16, 24, 44))
be.setFPS(120)
be.camera.pos(0, 0, 0)
speaker = be.loadModel("sphere", pos=(0, 0, -5), color=(255, 171, 60))
floor = be.loadModel("cube", pos=(0, -1, -5), scale=(11, 0.2, 4), color=(48, 111, 160))
tone = be.loadSound(str(Path(__file__).with_name("spatial_demo.wav")))
voice = speaker.playSound(tone, volume=0.65, loop=True, minDistance=3, maxDistance=13)
time = 0
z = 0

while be.running() and not be.keyPressed("escape"):
    dt = be.deltaTime()
    time += dt
    z += (be.keyDown("s") - be.keyDown("w")) * 4 * dt
    z = max(-4, min(9, z))
    be.camera.rotate(yaw=(be.keyDown("d") - be.keyDown("a")) * 90 * dt)
    if be.keyPressed("r"):
        z = 0
        be.camera.yaw(0)
    be.camera.pos(0, 0, z)
    if be.keyPressed("space"):
        if be.isSoundPaused(voice):
            be.resumeSound(voice)
        else:
            be.pauseSound(voice)
    speaker.pos(4 * math.sin(time), 0, -5)
    speaker.render()
    floor.render()
    be.flip()

be.quit()
