"""Arraste os objetos, clique para alternar o acabamento e use R para alternar o RT."""
import sys
import tre as be


def main(smoke):
    be.start(400 if smoke else 1200,225 if smoke else 675,"Stella · Clique e arraste · R alterna o RT")
    try:
        be.windowColor((20,28,50))
        be.setMouseCap(False)
        be.setFPS(60)
        scene = [
            be.loadModel("cube",pos=(-1.65,0,-5),rotation=(25,32,7),color=(252,143,81)),
            be.loadModel("sphere",pos=(0,0,-5),color=(85,189,255),radius=.72),
            be.loadModel("cube",pos=(1.65,0,-5),rotation=(23,56,14),color=(103,229,187))
        ]
        for obj in scene:
            be.setPBR(obj,metallic=.1,roughness=.45)
        pointer = be.mouse3D(scene,drag=True)
        be.setPostEffects(hdr=True,exposure=1.35)
        metal = set()
        rays = False
        frames = 0
        while be.running():
            if be.keyPressed("R") or (smoke and frames==2):
                rays = not rays
                be.setRayTracing(rays,mode="hybrid",backend="gpu",width=320 if smoke else 800)
            event = pointer.update()
            obj = event["click"]
            if obj is not None:
                i = scene.index(obj)
                metal.symmetric_difference_update({i})
                be.setPBR(obj,metallic=.9 if i in metal else .1,roughness=.2 if i in metal else .45)
            for obj in scene:
                obj.material(emission=.28 if obj is pointer.hover else .06)
                obj.render()
            be.flip()
            if rays and be.rayTracingInfo()["fallback"]:
                raise RuntimeError(be.rayTracingInfo()["fallback"])
            frames += 1
            if smoke and frames==4:
                print("PICKING_DEMO_OK")
                break
    finally:
        be.quit()


if __name__=="__main__":
    main("--smoke" in sys.argv)
