import tre as be


def on_event(game, name, data):
    if name == "player_spawned":
        be.camera.pitch(30)
        follow(data)
        game.shared["camera_ready"] = True


def follow(ball):
    x, y, z = ball.pos()
    be.camera.pos(x, y+5, z+8)


def update(game, dt):
    if game.shared.get("camera_ready"):
        follow(game.shared["ball"])
