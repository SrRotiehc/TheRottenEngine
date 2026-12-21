from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "Scout | 1 Idle   2 Walk   3 Wave   Space Pause   E Antenna   R Reset")
be.camera.pos(0, 2.8, 7)
be.camera.pitch(10)
be.camera.fov(35)

floor = be.loadModel("cylinder", pos=(0, -0.1, 0), scale=(4, 0.2, 4))
scout = be.loadModel(str(engine / "Scout.gltf"))
scout.playAnimation("Idle")

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("1"):
        scout.playAnimation("Idle", fade=0.2)
    if be.keyPressed("2"):
        scout.playAnimation("Walk", fade=0.2)
    if be.keyPressed("3"):
        scout.playAnimation("Wave", fade=0.2)
    if be.keyPressed("space"):
        if scout.isAnimationPlaying():
            scout.pauseAnimation()
        else:
            scout.resumeAnimation()
    if be.keyPressed("e"):
        scout.setNode("Antenna", scale=(1, 1.75, 1))
    if be.keyPressed("r"):
        scout.resetNode()
        scout.playAnimation("Idle", restart=True)

    floor.render()
    scout.render()
    be.flip()

be.quit()
