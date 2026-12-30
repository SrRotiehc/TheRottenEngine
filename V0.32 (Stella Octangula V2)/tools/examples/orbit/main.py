"""Órbita. Colete os oito cristais com WASD. F alterna o Frame Gen, R reinicia."""
import math
from pathlib import Path
import sys

import tre as be


def main(smoke=False):
    be.start(640 if smoke else 1280, 360 if smoke else 720, "Órbita")
    try:
        be.setFPS(0 if smoke else 72)
        be.windowColor((12, 19, 38))
        be.camera.pos(0, 8.8, 9.3)
        be.camera.pitch(44)
        be.lighting.direction(-.5, -1, -.25)
        be.lighting.ambient(.5)
        modes = ("hybrid", "off", "flow", "cascade")
        mode = 0
        be.setFrameInterpolation(True, mode=modes[mode], multiplier=2)
        floor = be.loadModel("cube", pos=(0, -.2, 0), scale=(13, .4, 10), color=(53, 79, 116))
        player = be.loadSphere(radius=.38, color=(255, 160, 68))
        be.setPBR(player, metallic=.18, roughness=.3)
        player.addPhysics("dynamic", "sphere", gravity=False)
        be.setCCD(player)
        ui = be.createUI(size=(1280, 720))
        prefab = be.loadPrefab(Path(__file__).with_name("shard.json"))
        gems = []

        def reset():
            for item in gems:
                item.close()
            gems.clear()
            player.pos(0, .39, 0)
            player.velocity(0, 0, 0)
            for i in range(8):
                theta = i * math.pi / 4
                item = prefab.spawn((4.6 * math.sin(theta), .5, 3.4 * math.cos(theta)), time=i*.3)
                item.scripts.watch(not smoke)
                gems.append(item)

        reset()
        count = 0
        while be.running() and not be.keyPressed("escape"):
            if be.keyPressed("r"):
                reset()
            if be.keyPressed("f"):
                mode = (mode + 1) % len(modes)
                name = modes[mode]
                be.setFrameInterpolation(name != "off", mode=name if name != "off" else "blend", cut=True)
            x, _, z = player.pos()
            player.pos(max(-6, min(x, 6)), .39, max(-4.5, min(z, 4.5)))
            dx = be.keyDown("d") - be.keyDown("a")
            dz = be.keyDown("s") - be.keyDown("w")
            speed = 6 / max(1., math.hypot(dx, dz))
            player.velocity(dx * speed, 0, dz * speed)
            for item in gems[:]:
                if math.dist(player.pos(), item.model.pos()) < .75:
                    gems.remove(item)
                    item.close()
            floor.render()
            player.render()
            ui.begin()
            ui.progress("cristais", (435, 34, 410, 12), 1 - len(gems) / 8)
            be.flip()
            count += 1
            if count % 18 == 0:
                info = be.renderStats()
                goal = f"{8-len(gems)}/8" if gems else "Completo! R joga de novo"
                be.windowTitle(f"Órbita  ·  {goal}  ·  {modes[mode]}  ·  "
                               f"{info['realFPS']:.1f} reais / {info['presentFPS']:.1f} enviados")
            if smoke and count == 5:
                assert all(gem.data["time"] > i*.3 for i, gem in enumerate(gems))
                assert be.renderStats()["interpolatedFrames"] == 1
                break
    finally:
        be.quit()


if __name__ == "__main__":
    main("--smoke" in sys.argv)
