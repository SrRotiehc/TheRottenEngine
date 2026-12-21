from pathlib import Path
import sys

engine = Path(__file__).resolve().parents[2] / "V0.25 (Black Rainbows)"
sys.path.insert(0, str(engine / "Compilations"))
import tre as be

be.start(960, 540, "1 Skinning   2 Instancing   3 HUD batching   S Stats")
be.camera.pos(0, 3.6, 7.8)
be.camera.pitch(16)
be.camera.fov(39)
be.setHudBatching(True)

scout = be.loadModel(str(engine / "Scout.gltf"))
scout.playAnimation("Wave")
tile = be.loadModel("cube", scale=(0.96, 0.2, 0.96), color=(100, 160, 205))
grid = [(x, -0.1, z) for x in range(-5, 6) for z in range(-4, 4)]
dot = be.loadHud("circle", size=(16, 16))
skinning = instancing = batching = True

while be.running() and not be.keyPressed("escape"):
    if be.keyPressed("1"):
        skinning = not skinning
        be.setGpuSkinning(skinning)
    if be.keyPressed("2"):
        instancing = not instancing
        be.setInstancing(instancing)
    if be.keyPressed("3"):
        batching = not batching
        be.setHudBatching(batching)

    tile.renderInstances(grid)
    scout.render()
    for i, enabled in enumerate((skinning, instancing, batching)):
        color = (70, 220, 160) if enabled else (255, 110, 60)
        dot.render(pos=(20 + i * 24, 20), color=color)
    be.flip()
    if be.keyPressed("s"):
        print(be.renderStats())

be.quit()
