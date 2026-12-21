from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be


def scene():
    floor = be.loadModel("cube", pos=(0, -0.1, 0), scale=(16, 0.2, 12))
    ball = be.loadModel("sphere", pos=(-1.3, 1, 0), scale=2, color=(245, 110, 50))
    box = be.loadModel("cube", pos=(1.3, 0.8, 0), scale=1.6, color=(78, 122, 215))
    return floor, ball, box


if __name__ == "__main__":
    be.start(960, 540, "Lighting | L Toggle   R Reload")
    be.camera.pos(0, 3, 6)
    be.camera.pitch(19)
    floor, ball, box = scene()
    enabled = True

    while be.running() and not be.keyPressed("escape"):
        if be.keyPressed("l"):
            enabled = not enabled
            be.setLighting(enabled)
        if be.keyPressed("r"):
            be.loadLighting(str(engine / "lighting.txt"))
            enabled = True

        box.rotate(y=30 * be.deltaTime())
        floor.render()
        ball.render()
        box.render()
        be.flip()

    be.quit()
