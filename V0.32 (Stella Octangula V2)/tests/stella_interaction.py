"""Verify pointer capture, posed geometry and desktop hybrid material rendering."""
import math
import tempfile
from pathlib import Path


def verify(be,call):
    be.start(192,128)
    try:
        be.setFPS(0)
        be.camera.pos(0,0,0)
        be.setPhysicsAuto(False)
        be.setLighting(True)
        center = (96,64)
        near = be.loadModel("cube",pos=(0,0,-3),rotation=(0,25,0),scale=(1.1,1.2,.8))
        far = be.loadModel("cube",pos=(0,0,-5))
        hit = call(be.pick3D,[far,near],xy=center)
        assert hit and hit[0] is near and 2<hit[1]<3 and math.isclose(hit[2][2],-hit[1])
        assert not be.pick3D(near,xy=center,distance=1)
        assert not be.pick3D(near,xy=(-1,64))
        far.addPhysics("static")
        assert be.pick3D(xy=center)[0] is far
        assert be.pick3D(xy=center,mask=0) is None
        pointer = call(be.mouse3D,[far,near],drag=True)
        assert call(pointer.update,xy=center,down=True)["enter"] is near and pointer.held is near
        click = pointer.update(xy=center,down=False)
        assert click["release"] is near and click["click"] is near
        assert pointer.update(xy=center,down=True)["press"] is near
        event = pointer.update(xy=(127,68),down=True)
        assert event["drag"][0]>0 and near.pos()[0]>0
        assert pointer.update(xy=(127,68),down=False)["click"] is None
        assert pointer.update(xy=(127,68),down=True,blocked=True)["press"] is None
        be.camera.rotate(12,5,10,True)
        xy = be.camera.worldToScreen(far.pos())[:2]
        assert be.pick3D(far,xy=xy)[0] is far
        be.camera.yaw(0)
        be.camera.pitch(0)
        be.camera.rotate(0,0,-be.camera.roll(),True)
        near.unload()
        far.unload()
        print("PICK3D_OK")

        def capture(obj):
            obj.render()
            frame = be.captureFrame()[2]
            be.flip()
            info = be.rayTracingInfo()
            assert info["backend"]=="gpu" and not info["fallback"],info
            return frame,info

        actor = be.loadModel(str(Path(__file__).resolve().parents[1]/"Scout.gltf"),pos=(0,-.9,-4))
        actor.animationAuto(False)
        actor.playAnimation("Walk")
        be.setGpuSkinning(True)
        actor.render()
        be.flip()
        be.setRayTracing(True,backend="gpu",mode="hybrid",width=96,bounces=0)
        first,info = capture(actor)
        frozen = be.raytraceImage([actor],64,48,bounces=0)[2]
        assert capture(actor)[1]["cacheHits"]>info["cacheHits"]
        actor.animationTime(.33)
        second,moved = capture(actor)
        assert moved["geometryUpdates"]>info["geometryUpdates"] and first!=second
        assert frozen!=be.raytraceImage([actor],64,48,bounces=0)[2]
        assert be.pick3D(actor,xy=center)
        actor.unload()
        print("ANIMATED_RAYS_OK",moved["geometryUpdates"])

        cube = be.loadModel("cube",pos=(0,0,-3),transparent=False,color=(140,84,48))
        def tex(rgb):
            return be.createImage(1,1,bytes((*rgb,255)))
        cube.texture(tex((250,245,240)))
        cube.normalMap(tex((128,128,255)))
        cube.material(specular=.1,shininess=16,emission=0)
        be.setPBR(cube,metallic=.6,roughness=.7,orm=tex((210,205,87)))
        plain,before = capture(cube)
        assert before["textureSlots"]==3 and before["surfaceSlots"]==1,before
        cube.material(emission=.75)
        glowing,after = capture(cube)
        assert plain!=glowing and before["geometryUpdates"]==after["geometryUpdates"]
        assert after["materialUpdates"]>before["materialUpdates"]
        cube.material(emission=0)
        be.setPBR(cube,metallic=1.,roughness=.2,orm=tex((0,255,255)))
        assert capture(cube)[0]!=plain
        print("HYBRID_MATERIALS_OK",after["textureSlots"])
        # Adjacent imported ranges use different textures and UV indices.
        be.setLighting(False)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name,rgb in (("left",(255,0,0)),("right",(0,255,0))):
                be.saveImage(str(root/(name+".png")),1,1,bytes((*rgb,255)))
            (root/"two.mtl").write_text("newmtl left\nKd 1 1 1\nmap_Kd left.png\nnewmtl right\nKd 1 1 1\nmap_Kd right.png\n")
            (root/"two.obj").write_text("""mtllib two.mtl
v -2 -1 0
v 0 -1 0
v 0 1 0
v -2 1 0
v 2 -1 0
v 2 1 0
vt 0 0
vt 1 0
vt 1 1
vt 0 1
usemtl left
f 1/1 2/2 3/3 4/4
usemtl right
f 2/1 5/2 6/3 3/4
""")
            obj = be.loadModel(str(root/"two.obj"),pos=(0,0,-3),transparent=False)
            be.setRayTracing(True,mode="hybrid",backend="gpu",bounces=0)
            obj.render()
            w,h,rgba = be.captureFrame()
            be.flip()
            info = be.rayTracingInfo()
            def pixel(x):
                i = (h//2*w+x)*4
                return tuple(rgba[i:i+3])
            print("RAY_RANGES_OK",pixel(w//2-15),pixel(w//2+15))
            assert not info["fallback"] and info["textureSlots"]==2
            assert pixel(w//2-15)==(255,0,0) and pixel(w//2+15)==(0,255,0)
    finally:
        be.quit()


if __name__=="__main__":
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
