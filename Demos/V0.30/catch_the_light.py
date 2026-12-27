"""Catch the Light — a small asset-free 2D game made with Hana."""
from pathlib import Path
import argparse
import random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "V0.30 (Hana)" / "Compilations"))
import tre as be

W, H = 640, 420
TARGET = 12
RADIUS = 13
PADDLE_W = 84
PADDLE_Y = H - 44


class Game:
    def __init__(self, seed=72):
        self.rng = random.Random(seed)
        self.reset()

    def reset(self):
        self.x = W / 2
        self.score, self.lives = 0, 3
        self.drops = [self.drop(-i * 80 - 30) for i in range(6)]

    def drop(self, y):
        return [self.rng.uniform(20, W - 20), y,
                self.rng.uniform(95, 155), self.rng.random() < .27]

    @property
    def finished(self):
        return self.score >= TARGET or self.lives == 0

    def step(self, dt, direction):
        sparks = []
        if self.finished:
            return sparks
        self.x = min(W-PADDLE_W/2, max(PADDLE_W/2, self.x + direction*340*dt))
        for i, drop in enumerate(self.drops):
            x, y, speed, bad = drop
            next_y = y + speed*dt
            crossed = y+RADIUS <= PADDLE_Y and next_y+RADIUS >= PADDLE_Y
            if crossed and abs(x-self.x) <= PADDLE_W/2+RADIUS:
                if bad:
                    self.lives = max(0, self.lives-1)
                else:
                    self.score = min(TARGET, self.score+1)
                    sparks.append((x, PADDLE_Y))
                self.drops[i] = self.drop(-self.rng.uniform(35, 160))
                if self.finished:
                    break
            elif next_y - RADIUS > H:
                self.drops[i] = self.drop(-self.rng.uniform(35, 160))
            else:
                drop[1] = next_y
        return sparks


def main(smoke=False):
    be.setFPS(0 if smoke else 60)
    be.start(W, H, "Catch the Light")
    be.windowResizable(False)
    be.windowColor((12, 16, 32))
    paddle = be.loadHud("square", size=(PADDLE_W, 10), color=(90, 205, 245))
    light = be.loadHud("circle", size=(2*RADIUS, 2*RADIUS), color=(255, 211, 96))
    hazard = be.loadHud("circle", size=(2*RADIUS, 2*RADIUS), color=(238, 62, 116))
    life = be.loadHud("circle", size=(12, 12), color=(90, 205, 245))
    goal = be.loadHud("square", size=(14, 8), color=(255, 211, 96))
    divider = be.loadHud("square", pos=(0, 30), size=(W, 1), color=(50, 65, 86))
    particles = be.createParticles("square", 96, mode="2D", size=(4, 4), seed=72)
    particles.velocity(0, -60)
    particles.spread(80, 70)
    particles.gravity(0, 180)
    particles.lifetime(.45)
    particles.emission(0)
    particles.colorOverLife((255, 220, 110), (230, 100, 30))
    particles.opacityOverLife(1, 0)
    game = Game()
    frames, last = 0, None

    if smoke:
        # Prove game mechanics as well as renderer startup: simulate a catch,
        # a hazard and restart using the same game-state methods as gameplay.
        game.drops[0] = [game.x, PADDLE_Y - RADIUS - 1, 150, False]
        assert game.step(.02, 0) and game.score == 1
        game.drops[0] = [game.x, PADDLE_Y - RADIUS - 1, 150, True]
        game.step(.02, 0)
        assert game.lives == 2
        game.reset()
        assert (game.score, game.lives) == (0, 3)

    try:
        while be.running() and not be.keyDown("escape"):
            if game.finished and be.keyPressed("r"):
                game.reset()
            direction = int(be.keyDown("right") or be.keyDown("d")) - int(be.keyDown("left") or be.keyDown("a"))
            for x, y in game.step(1/60 if smoke else be.deltaTime(), direction):
                particles.pos(x, y)
                particles.emit(12)

            gold, red = [], []
            for x, y, _, bad in game.drops:
                (red if bad else gold).append((x-RADIUS, y-RADIUS))
            light.renderInstances(gold)
            hazard.renderInstances(red)
            paddle.render(pos=(game.x-PADDLE_W/2, PADDLE_Y))
            particles.render()
            divider.render()
            life.renderInstances([(14+i*18, 10) for i in range(game.lives)])
            goal.renderInstances([(W-24-i*17, 12) for i in range(game.score)])
            state = (game.score, game.lives, game.finished)
            if state != last:
                result = "WIN! R to restart" if game.score == TARGET else "GAME OVER — R to restart" if game.finished else "Arrows/A,D | gold only"
                be.windowTitle(f"Catch the Light | {game.score}/{TARGET} | lives {game.lives} | {result}")
                last = state
            be.flip()
            frames += 1
            if smoke and frames >= 12:
                assert be.renderStats()["hudDraws"] > 0
                break
    finally:
        be.quit()
    if smoke:
        print("CATCH_THE_LIGHT_OK")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke", action="store_true")
    main(p.parse_args().smoke)
