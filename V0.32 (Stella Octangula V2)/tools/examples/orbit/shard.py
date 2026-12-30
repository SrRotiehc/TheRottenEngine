"""Salve o arquivo durante o jogo para experimentar outra velocidade."""
import math
import tre as be


def start(game):
    model = game.shared["model"]
    be.setPBR(model, metallic=.35, roughness=.25)


def fixed_update(game, dt):
    data = game.shared["data"]
    data["time"] += dt
    model = game.shared["model"]
    x, _, z = model.pos()
    model.pos(x, .52 + .16 * math.sin(data["time"] * 3), z)
    model.rotate(0, data["speed"] * dt, 0)


def render(game):
    game.shared["model"].render()
