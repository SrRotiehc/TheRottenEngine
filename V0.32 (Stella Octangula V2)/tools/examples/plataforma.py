"""Uma malha com um vão. Espaço solta as bolas de novo. M alterna mesh e box."""
import sys
import tre as be

smoke = "--smoke" in sys.argv
be.start(800, 450, "Stella Octangula V2 | M troca a colisão | Espaço reinicia")
try:
    be.setFPS(60)
    be.windowColor((22, 28, 44))
    be.camera.pos(0, 4.2, 6.5)
    be.camera.pitch(32)
    be.lighting.direction(-.4, 1, .5)
    be.lighting.ambient(.5)

    plataforma = be.loadModel("cube", color=(103, 184, 201))
    vertices, faces = [], []

    def piso(x1, x2, z1, z2):
        i = len(vertices)
        vertices.extend([(x1,0,z1), (x1,0,z2), (x2,0,z2), (x2,0,z1)])
        faces.extend([(i,i+1,i+2), (i,i+2,i+3)])

    # Quatro faixas de uma única malha deixam uma abertura central de 2 x 2.
    piso(-4, -1, -2.5, 2.5)
    piso(1, 4, -2.5, 2.5)
    piso(-1, 1, -2.5, -1)
    piso(-1, 1, 1, 2.5)
    plataforma.setMesh(vertices, faces)
    modo = "mesh"
    plataforma.addPhysics("static", collider=modo)
    bolas = [be.loadModel("sphere", color=cor) for cor in
             [(247, 203, 98), (255, 100, 62), (247, 203, 98)]]
    for bola in bolas:
        bola.addPhysics("dynamic", collider="sphere", restitution=.15)

    def soltar():
        for x, bola in zip((-2, 0, 2), bolas):
            bola.pos(x, 2, 0)
            bola.velocity(0, 0, 0)
            bola.angularVelocity(0, 0, 0)

    soltar()
    if smoke:
        be.setPhysicsAuto(False)
    while be.running() and not be.keyPressed("escape"):
        if be.keyPressed("m"):
            modo = "box" if modo == "mesh" else "mesh"
            plataforma.removePhysics()
            plataforma.addPhysics("static", collider=modo)
            print("Colisor", modo)
            soltar()
        if be.keyPressed("space"):
            soltar()
        if smoke:
            be.stepPhysics(1)
            assert bolas[0].isGrounded() and bolas[2].isGrounded()
            assert bolas[1].pos()[1] < -2
        plataforma.render()
        for bola in bolas:
            bola.render()
        be.flip()
        if smoke:
            break
finally:
    be.quit()
