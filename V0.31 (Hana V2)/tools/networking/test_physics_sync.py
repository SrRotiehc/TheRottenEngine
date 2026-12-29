"""Live TRE bodies over TCP. Only flip() drives the binding updates."""
import time
import tre
from tre_host import MatchHost, find_match
from tre_physics import PhysicsSync

tre.start(160,90)
try:
    tre.setFPS(120)
    tre.setPhysicsAuto(False)
    tre.setPhysicsAuto2D(False)
    with MatchHost(tick_rate=40) as host:
        with find_match(host.start(),deltas=True,compression=True) as client:
            game=host.room(client.room_id)
            with PhysicsSync(game) as tx, PhysicsSync(client,interpolate=False) as rx:
                source=tre.loadSphere(pos=(1,2,-5))
                source.addPhysics("dynamic")
                tx.track("ball",source)
                target=rx.track("ball",tre.loadModel("cube"))
                actor=tre.loadHud("circle")
                actor.addPhysics("dynamic")
                tx.track("hud",actor)
                view=rx.track("hud",tre.loadHud("square"))
                for obj in (target,view):
                    obj.addPhysics("dynamic")
                source.velocity(1,2,3)
                source.angularVelocity(1,2,3)
                actor.velocity(4,5)
                actor.angularVelocity(6)
                source.rotation(5,15,359.99)
                actor.rotation(35)
                tre.stepPhysics(.01)
                tre.stepPhysics2D(.01)
                deadline=time.monotonic()+4
                while time.monotonic()<deadline:
                    tre.flip()
                    if target.velocity()[0] and view.velocity()[0]:
                        break
                for a,b in ((source,target),(actor,view)):
                    for method in ("pos","velocity","rotation","angularVelocity"):
                        x,y=getattr(a,method)(),getattr(b,method)()
                        if not isinstance(x,tuple):
                            x,y=(x,),(y,)
                        for v,w in zip(x,y,strict=True):
                            delta = ((v-w+180)%360-180) if method=="rotation" else v-w
                            assert abs(delta)<.0001,(method,x,y)
                print("TRE_HOST_PHYSICS_OK")
finally:
    tre.quit()
