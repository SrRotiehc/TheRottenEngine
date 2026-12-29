"""TRE 0.31. Mova a bola com WASD, pule com espaço e alterne o RT com R."""
import sys
import tre as be

smoke = "--smoke" in sys.argv
be.start(640,360,"Hana V2 | Bola")
try:
    be.setFPS(60)
    be.bindAction("pular",["space","gamepad_a","touch:0.5,0,1,1"])
    be.bindAction("leste",["d","axis:+leftx"])
    be.bindAction("oeste",["a","axis:-leftx"])
    be.camera.pitch(30)
    piso = be.loadModel("cube",pos=(0,-.25,0),scale=(10,.5,10),color=(164,196,217))
    piso.addPhysics("static")
    bola = be.loadSphere(pos=(0,1,0),color=(255,110,55))
    bola.addPhysics("dynamic",friction=.5,restitution=.3)
    be.lighting.direction(-.4,-1,-.5)
    be.lighting.ambient(.4)
    rt = False
    quadro = 0
    while be.running() and not be.keyPressed("escape"):
        if be.keyPressed("r") or (smoke and quadro==1):
            rt = not rt
            be.setRayTracing(rt,backend="gpu" if smoke else "auto")
        bola.force((be.actionAxis("oeste","leste")*8,0,(be.keyDown("s")-be.keyDown("w"))*8))
        if be.actionPressed("pular") and bola.isGrounded():
            bola.applyImpulse((0,6,0))
        x,y,z = bola.pos()
        be.camera.pos(x,y+5,z+8)
        piso.render()
        bola.render()
        be.flip()
        quadro += 1
        if smoke and quadro>=3:
            assert be.rayTracingInfo()["backend"]=="gpu"
            break
finally:
    be.quit()
