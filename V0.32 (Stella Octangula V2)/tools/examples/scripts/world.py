import tre as be


def start(game):
    floor = be.loadModel("cube", pos=(0,-.25,0), scale=(10,.5,10), color=(164,196,217))
    floor.addPhysics("static")
    game.shared["floor"] = floor
    be.lighting.direction(-.4,-1,-.5)
    be.lighting.ambient(.4)


def render(game):
    game.shared["floor"].render()


def stop(game):
    game.shared.pop("floor", None)
