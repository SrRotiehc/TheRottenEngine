"""A/D select a block, W/S move it, Space flips its marker, Esc exits."""
from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "TRE | A/D select   W/S move   Space flip   Esc exit")
be.windowColor((17, 24, 42))
be.camera.pos(0, 0, 0)

block = be.loadModel("cube", pos=(-3, -0.7, -7), color=(76, 147, 233))
row = [block] + block.repeat(6)
row[1].color((62, 215, 169))
row[5].scale((1, 1.5, 1))

variant = block.clone((0, 1.8, -7), scale=0.8, color=(246, 129, 100))
variant.setVertex(0, (0, 1, 0))
variant.addAnimation("Float", [
    {"time": 0, "pos": (0, 0, 0)},
    {"time": 1, "pos": (0, 0.4, 0)},
    {"time": 2, "pos": (0, 0, 0)},
])
variant.playAnimation("Float")

selected = 3
marker = be.loadModel("cone", scale=0.4, color=(255, 209, 75), lit=False)
marker.rotation(180, 0, 0)
marker.attachTo(row[selected], 1.1, pitch=-90)

while be.running() and not be.keyPressed("escape"):
    change = be.keyPressed("d") - be.keyPressed("a")
    if change:
        selected = (selected + change) % len(row)
        marker.attachTo(row[selected], 1.1, pitch=-90)
    if be.keyPressed("space"):
        marker.rotate(x=180)

    direction = be.keyDown("w") - be.keyDown("s")
    row[selected].move(y=direction * 2, perSecond=True)
    variant.rotate(y=45 * be.deltaTime())
    for part in row:
        part.render()
    variant.render()
    marker.render()
    be.flip()

be.quit()
