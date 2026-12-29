import tre as be
from ..settings import FORCE, JUMP


def start(game):
    ball = be.loadSphere(pos=(0,1,0), color=(255,110,55))
    ball.addPhysics("dynamic", friction=.5, restitution=.3)
    ball.airDrag(.5)
    game.shared.update(ball=ball, ticks=0)
    game.emit("player_spawned", ball)


def update(game, dt):
    game.shared["ticks"] += 1
    ball = game.shared["ball"]
    x = be.keyDown("d") - be.keyDown("a")
    z = be.keyDown("s") - be.keyDown("w")
    ball.force((x*FORCE, 0, z*FORCE))
    if be.keyPressed("space") and ball.isGrounded():
        ball.applyImpulse((0,JUMP,0))


def render(game):
    game.shared["ball"].render()


def stop(game):
    game.shared.pop("ball", None)
