from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "Physics | A/D Move   Space Jump   R Reset")
be.camera.pos(0, 3.5, 9)
be.camera.pitch(14)
floor = be.loadModel("cube", pos=(0, -0.2, 0), scale=(12, 0.4, 4))
floor.addPhysics("static")
step = be.loadModel("cube", pos=(3, 0.5, 0), scale=(2, 1, 2), color=(80, 120, 190))
step.addPhysics("static")
ball = be.loadModel("sphere", pos=(0, 2, 0), color=(255, 110, 55))
ball.addPhysics(friction=0.15)

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("r") or ball.pos()[1] < -5:
        ball.pos(0, 2, 0)
        ball.velocity(0, 0, 0)
    direction = int(be.keyDown("d")) - int(be.keyDown("a"))
    ball.force((12 * direction, 0, 0))
    if be.keyPressed("space") and ball.isGrounded():
        ball.applyImpulse((0, 6, 0))

    floor.render()
    step.render()
    ball.render()
    be.flip()

be.quit()
