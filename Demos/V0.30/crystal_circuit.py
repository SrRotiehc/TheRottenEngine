"""Crystal Circuit — an asset-free, top-down 3D collection game."""
from pathlib import Path
import argparse
import math
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "V0.30 (Hana)" / "Compilations"))
import tre as be

CRYSTALS = [(-3,-3), (3,-3), (-3,3), (3,3), (0,-3), (0,3)]
TARGET = len(CRYSTALS)


class Circuit:
    def __init__(self):
        self.reset()

    def reset(self):
        self.x = self.z = self.elapsed = 0.
        self.remaining = list(CRYSTALS)
        self.lives = 3
        self.cooldown = 0.

    @property
    def finished(self):
        return not self.remaining or not self.lives

    def obstacles(self):
        return [(2.2 * math.cos(self.elapsed * 1.4), 0),
                (0, 2.2 * math.sin(self.elapsed * 1.7 + 1))]

    def step(self, dt, dx, dz):
        if self.finished:
            return []
        self.elapsed += dt
        self.cooldown = max(0., self.cooldown - dt)
        norm = max(1., math.hypot(dx, dz))
        self.x = max(-4.1, min(4.1, self.x+dx/norm*3.6*dt))
        self.z = max(-4.1, min(4.1, self.z+dz/norm*3.6*dt))
        collected = [p for p in self.remaining if math.hypot(self.x-p[0], self.z-p[1]) < .64]
        self.remaining = [p for p in self.remaining if p not in collected]
        if not self.cooldown and any(math.hypot(self.x-x, self.z-z) < .80 for x,z in self.obstacles()):
            self.lives = max(0,self.lives-1)
            self.cooldown = 1.
        return collected


def main(smoke=False):
    be.setFPS(0 if smoke else 60)
    be.start(700, 500, "Crystal Circuit")
    be.windowResizable(False)
    be.windowColor((9, 14, 25))
    be.camera.pos(0, 10, 12)
    be.camera.yaw(0)
    be.camera.pitch(40)
    be.camera.fov(45)
    be.lighting.ambient(.55)
    be.lighting.indirect(0)

    floor = be.loadModel("cube", pos=(0,-.13,0), scale=(9,.25,9), color=(39,65,75))
    tiles = be.loadModel("cube", scale=(.92,.025,.92), color=(47,79,91), castShadow=False)
    grid = tiles.staticInstances([(x,.01,z) for x in range(-4,5) for z in range(-4,5)], cellSize=3)
    player = be.loadSphere(radius=.31, segments=24, rings=12, color=(82,208,255))
    player.castShadow(False)
    player.light((110,220,255), radius=3, intensity=1.4, offset=(0,.8,0))
    crystal = be.loadModel("cube", scale=(.38,.64,.38), color=(255,207,105), castShadow=False)
    obstacle = be.loadSphere(radius=.48, segments=20, rings=10, color=(244,73,114), lit=False)
    obstacle.castShadow(False)
    sparks = be.createParticles("sphere", 64, mode="3D", size=.08, seed=15)
    sparks.velocity(0,1.8,0)
    sparks.spread(1.2,.9,1.2)
    sparks.gravity(0,-2.6,0)
    sparks.lifetime(.55)
    sparks.emission(0)
    sparks.colorOverLife((255,222,110),(110,190,255))
    sparks.opacityOverLife(1,0)
    life = be.loadHud("circle",size=(13,13),color=(82,208,255))
    game = Circuit()
    if smoke:
        game.x,game.z = CRYSTALS[0]
        assert game.step(0,0,0) == [CRYSTALS[0]]
        game.x,game.z = game.obstacles()[0]
        game.step(0,0,0)
        assert game.lives == 2
        game.reset()
    frames, prev = 0, None
    try:
        while be.running() and not be.keyDown("escape"):
            if game.finished and be.keyPressed("r"):
                game.reset()
            dt=1/60 if smoke else be.deltaTime()
            dx=int(be.keyDown("d") or be.keyDown("right"))-int(be.keyDown("a") or be.keyDown("left"))
            dz=int(be.keyDown("s") or be.keyDown("down"))-int(be.keyDown("w") or be.keyDown("up"))
            for x,z in game.step(dt,dx,dz):
                sparks.pos(x,.4,z)
                sparks.emit(12)
            player.pos(game.x,.34,game.z)
            player.color((245,245,255) if game.cooldown and int(game.cooldown*12)%2 else (82,208,255))
            floor.render()
            grid.render()
            positions=[(x,.42+.08*math.sin(game.elapsed*3+i),z) for i,(x,z) in enumerate(game.remaining)]
            crystal.renderInstances(positions, rotations=[(20,(game.elapsed*80+i*20)%360,20) for i in range(len(positions))])
            obstacle.renderInstances([(x,.48,z) for x,z in game.obstacles()])
            player.render()
            sparks.render()
            life.renderInstances([(12+i*18,12) for i in range(game.lives)])
            state=(len(game.remaining),game.lives)
            if state!=prev:
                outcome="WIN! R to restart" if not game.remaining else "GAME OVER — R to restart" if not game.lives else "WASD | collect gold"
                be.windowTitle(f"Crystal Circuit | {TARGET-len(game.remaining)}/{TARGET} | lives {game.lives} | {outcome}")
                prev=state
            be.flip()
            frames+=1
            if smoke and frames>=12:
                assert be.renderStats()["draws3D"]>0 and be.renderStats()["objectLights"]>=1
                break
    finally:
        be.quit()
    if smoke:
        print("CRYSTAL_CIRCUIT_OK")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke",action="store_true")
    main(p.parse_args().smoke)
