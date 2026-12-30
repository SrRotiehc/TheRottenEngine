"""TRE 0.32. Mova a bola com WASD, pule com espaço e use R (RT), U (escala temporal) e F (interpolação)."""
import sys
import tre as be

smoke = "--smoke" in sys.argv
be.start(640,360,"Stella Octangula V2 | Bola")
try:
    be.setFPS(0 if smoke else 60)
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
    rt = temporal = fg = False
    quadro = 0
    while be.running() and not be.keyPressed("escape"):
        corte = be.keyPressed("r") or (smoke and quadro==1)
        if corte:
            rt = not rt
            be.setRayTracing(rt,backend="gpu" if smoke else "auto")
        if be.keyPressed("u") or (smoke and quadro==0):
            temporal = not temporal
            if temporal:
                be.setResolution(480,270)
                be.setUpscaling("temporal")
            else:
                be.setUpscaling()
                be.setResolution()
        if be.keyPressed("f") or (smoke and quadro==0):
            fg = not fg
            be.setFrameInterpolation(fg,mode="flow")
        if corte:
            if temporal:
                be.setUpscaling("temporal",cut=True)
            elif fg:
                be.setFrameInterpolation(True,mode="flow",cut=True)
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
            stats=be.renderStats()
            assert stats["interpolatedFrames"]==stats["motionPasses"]==stats["temporalFrames"]==1
            break
finally:
    be.quit()
