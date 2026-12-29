import tre as be


def start(game):
    be.camera.pitch(30)


def update(game, dt):
    x,y,z = game.shared["ball"].pos()
    be.camera.pos(x, y+5, z+8)
