from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "Right Scout | L Lighting   C Cast shadows   R Receive shadows")
be.camera.pos(0, 2.8, 7)
be.camera.pitch(10)
be.camera.fov(35)

floor = be.loadModel("cube", pos=(0, -0.1, 0), scale=(9, 0.2, 6))
asset = str(engine / "Scout.gltf")
left = be.loadModel(asset, pos=(-1.2, 0, 0))
right = be.loadModel(asset, pos=(1.2, 0, 0), lit=False, castShadow=False, receiveShadow=False)
left.playAnimation("Wave")
right.playAnimation("Wave")
lit = cast = receive = False

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("l"):
        lit = not lit
        right.lighting(lit)
    if be.keyPressed("c"):
        cast = not cast
        right.castShadow(cast)
    if be.keyPressed("r"):
        receive = not receive
        right.receiveShadow(receive)

    floor.render()
    left.render()
    right.render()
    be.flip()

be.quit()
