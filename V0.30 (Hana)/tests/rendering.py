"""Exercise rendering paths on the same OpenGL context and compare RGBA frames."""
import ctypes
from pathlib import Path
import runpy
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Compilations"))
import tre as be

gl = ctypes.CDLL("opengl32.dll" if sys.platform == "win32" else "libGL.so.1")
W, H = 192, 128


def capture():
    be.renderScene()
    data = (ctypes.c_ubyte * (W * H * 4))()
    gl.glReadPixels(0, 0, W, H, 0x1908, 0x1401, data)
    assert gl.glGetError() == 0
    stats = be.renderStats()
    be.flip()
    # The timer query completes and the next physics step runs during flip.
    after = be.renderStats()
    timings = {"cpuMs", "gpuMs", "physicsMs", "collisionChecks"}
    assert stats.keys() == after.keys()
    assert all(after[key] >= 0 for key in timings)
    assert all(stats[key] == after[key] for key in stats.keys()-timings), (stats, after)
    frame = bytes(data)
    assert max(frame[::4]) > 40
    return frame, stats


def compare(a, b):
    if a != b:
        # GPU arithmetic can move edges by a subpixel or round one channel.
        changed = sum(abs(x-y) > 2 for x, y in zip(a, b))
        assert changed < W * H * .002, changed


def instances(settings):
    box = be.loadModel("cube")
    pos = [(-1.7, .4, 0), (0, -.3, 0), (1.6, 0, 0)]
    rot = [(14, 25, 7), (0, 41, 38), (90, 0, 11)]
    scales = [(1, .7, .9), (.8, 1.4, 1), (1, 1, 1)]
    colors = [(255, 45, 10), (50, 230, 110), (80, 105, 250)]
    before = box.pos(), box.rotation(), box.scale(), box.color()
    for options in [dict(colors=colors[:1]), dict(scales=scales[:2]+[(0,1,1)]),
                    dict(rotations=rot[:2]+[(0,0,361)])]:
        try:
            box.renderInstances(pos, **options)
        except (TypeError, ValueError, RuntimeError):
            continue
        raise AssertionError(options)
    box.renderInstances([])
    for cfg in ["indirect=0", "indirect=.45", "enabled=false"]:
        settings.write_text("shadow_size=512\n" + cfg)
        be.loadLighting(str(settings))
        passes = 1 if cfg == "enabled=false" else 2
        be.setInstancing(False)
        box.renderInstances(pos, rot, scales, colors)
        reference, s = capture()
        assert s["draws3D"] == 3 * passes and not s["instancedDraws"], s
        be.setInstancing(True)
        be.loadLighting(str(settings))  # Force a fresh light pass too.
        box.renderInstances(pos, rot, scales, colors)
        result, s = capture()
        compare(reference, result)
        assert s["instancedDraws"] == s["draws3D"] == passes, s
        assert s["instances"] == 3 * passes, s
        assert before == (box.pos(), box.rotation(), box.scale(), box.color())
        if passes == 2:
            for args in zip(pos, rot, scales, colors):
                be.loadModel("cube", pos=args[0], rotation=args[1], scale=args[2], color=args[3]).render()
            auto, s = capture()
            compare(reference, auto)
            assert s["instancedDraws"] > 0, s
    be.setLighting(True)
    # Identical meshes with different lighting need separate camera draws.
    for lit in [True, True, False, True, True]:
        be.loadModel("cube", lit=lit, castShadow=False).render()
    _, s = capture()
    assert (s["draws3D"], s["instancedDraws"], s["instances"]) == (3, 2, 4), s
    be.setLighting(False)
    box.transparent(True)
    box.renderInstances(pos)
    _, s = capture()
    assert s["instancedDraws"] == 0 and s["draws3D"] == 6, s
    box.transparent(False)
    box.scale(.05)
    box.renderInstances([(0, 0, 0)] * 4098)
    _, s = capture()
    assert s["instancedDraws"] == 2 and s["instances"] == 4098, s


def cutouts(folder):
    # Four nearest-filtered pixels, including a hole. Fractional alpha
    # or linear filtering must keep the ordered translucent pass.
    def sprite(name, alpha):
        path=folder/name
        path.write_bytes(bytes([0,0,2]+[0]*9+[2,0,2,0,32,40]+
                               [30,180,255,alpha]+[50,120,250,255]*3))
        return be.loadModel("",str(path),transparent=True,smooth=False)
    tree=sprite("tree.tga",0)
    mist=sprite("mist.tga",120)
    pos=[(-1,0,0),(0,0,.2),(.6,0,0)]
    colors=[(255,255,255),(160,255,210),(255,170,140)]
    settings=folder/"cutouts.txt"
    for setting,passes in [("enabled=false",1),("indirect=0",2),("indirect=.55",2)]:
        settings.write_text("shadow_size=256\n"+setting+"\n")
        for model,smooth,masked in [(tree,False,True),(tree,True,False),(mist,False,False)]:
            model.smooth(smooth)
            be.setInstancing(False)
            be.loadLighting(str(settings))
            model.renderInstances(pos,colors=colors)
            reference,_=capture()
            be.setInstancing(True)
            be.loadLighting(str(settings))
            model.renderInstances(pos,colors=colors)
            frame,stats=capture()
            compare(frame,reference)
            assert stats["shadowDraws"]==passes-1,stats
            assert stats["draws3D"]==passes-1+(1 if masked else 6),stats
            assert stats["instancedDraws"]==passes-1+int(masked),stats
    be.setLighting(False)
    tree.smooth(False)
    tree.renderInstances(pos)
    _,stats=capture()
    assert stats["draws3D"]==1 and stats["instances"]==len(pos),stats
    print("CUTOUT_BATCH_OK")


def skin(path):
    make_skin = runpy.run_path(str(ROOT / "tests" / "animation.py"))["make_skin"]
    make_skin(path)
    actor = be.loadModel(str(path), scale=2)
    actor.animationAuto(False)
    actor.playAnimation("Turn")
    for edit in [False, True]:
        if edit:
            actor.setVertex(1, (.75, 0, 0))
        be.setGpuSkinning(False)
        actor.animationTime(.375)
        positions = [(-1.8, -.4, 0), (.7, 0, 0)]
        actor.renderInstances(positions)
        reference, s = capture()
        assert s["cpuPoses"] == 1 and not s["gpuPoses"], s
        be.setGpuSkinning(True)
        actor.renderInstances(positions)
        actual, s = capture()
        compare(reference, actual)
        assert s["gpuPoses"] == 1 and s["instancedDraws"] == 1, s
        actor.renderInstances(positions)
        again, s = capture()
        assert actual == again and s["poseBytes"] == 0
    actor.resetMesh()
    actor.setNode("Root", pos=(-30, 0, 0))
    actor.pos(60, 0, 0)
    actor.render()
    capture()  # Bind geometry outside the frustum, posed vertices inside.
    robot = be.loadModel(str(ROOT / "Scout.gltf"), pos=(0, -1.3, 0))
    robot.animationAuto(False)
    robot.playAnimation("Walk")
    robot.animationTime(.32)
    robot.setNode("Head", scale=(1.1, 1.2, 1))
    be.setLighting(True)
    robot.render()
    on, a = capture()
    be.setGpuSkinning(False)
    robot.render()
    off, b = capture()
    compare(off, on)
    assert 0 < a["poseBytes"] < b["poseBytes"], (a, b)
    be.setGpuSkinning(True)


def animated_shadows(settings):
    """Every incremental update must reproduce a fresh light pass."""
    wall = be.loadModel("cube", pos=(0,0,-1.8), scale=(18,10,.2))
    far = be.loadModel("sphere", pos=(-8,0,0), color=(55,160,220))
    actor = be.loadModel("cube", color=(210,110,50), rotation=(11,25,0))
    actor.addAnimation("Move", [dict(time=0,pos=(-1,0,0)),dict(time=1,pos=(1,0,0))])
    actor.playAnimation("Move")
    actor.animationAuto(False)

    def draw():
        wall.render()
        actor.render()
        far.render()
        return capture()

    size = 512
    for indirect in (0, .55):
        settings.write_text(f"shadow_size={size}\nshadow_distance=12\nindirect={indirect}")
        be.loadLighting(str(settings))
        actor.animationTime(.1)
        base, s = draw()
        assert s["shadowPixels"] == size*size, s
        actor.animationTime(.1)
        actor.setNode("@model", pos=(0,0,0))  # Re-evaluation, unchanged matrices.
        same, s = draw()
        assert base == same and s["shadowPixels"] == s["poseBytes"] == 0, s
        actor.animationTime(.7)
        moved, s = draw()
        assert 0 < s["shadowPixels"] < size*size//4 and s["poseBytes"] > 0, s
        assert moved != base
        be.loadLighting(str(settings))
        reference, full = draw()
        assert 0 < s["shadowDraws"] < full["shadowDraws"], (s,full)
        compare(moved, reference)
        for enabled in (False, True):
            actor.castShadow(enabled)
            partial, s = draw()
            assert 0 < s["shadowPixels"] < size*size//4, s
            be.loadLighting(str(settings))
            compare(partial, draw()[0])
        be.camera.pos(.00001, 0, 5)
        _, s = draw()
        assert s["shadowPixels"] == 0, s
        be.camera.pos(.1, 0, 5)
        shifted, s = draw()
        assert 0 < s["shadowPixels"] < size*size//32, s
        assert shifted != reference
        be.camera.pos(0, 0, 45)
        _, s = draw()
        assert s["shadowPixels"] == size*size, s
        be.camera.pos(0, 0, 5)
        actor.pos(100,0,0)
        actor.animationTime(.3)
        _, s = draw()
        assert s["poseBytes"] == 0, s
        actor.animationTime(.6)
        _, s = draw()
        assert s["poseBytes"] == s["shadowPixels"] == 0, s
        actor.resetMesh()  # A no-op reset while a skipped pose awaits first use.
        actor.pos(0,0,0)
        visible, s = draw()
        assert s["gpuPoses"] == 1, s
        be.loadLighting(str(settings))
        compare(visible, draw()[0])


def fixed_camera_motion(settings):
    """A looping mover must restore the old shadow and skip the gap."""
    size = 512
    floor = be.loadModel("cube", pos=(0,-.48,0), scale=(32,.2,32))
    mover = be.loadModel("cube", scale=.56, color=(200,80,35))
    middle = be.loadModel("sphere", scale=.7, color=(80,160,220))

    def draw():
        floor.render()
        middle.render()
        mover.render()
        return capture()

    be.camera.pos(0, 2, 5)
    be.camera.pitch(20)
    for indirect in (0, .55):
        settings.write_text(f"shadow_size={size}\nshadow_distance=8\nsun_direction=0 1 0\nindirect={indirect}")
        be.loadLighting(str(settings))
        mover.pos(-2,0,0)
        first, _ = draw()
        mover.move(.05,0,0)
        _, step = draw()
        assert 0 < step["shadowPixels"] < size*size//100, step
        for x in (2,-2,2):
            mover.pos(x,0,0)
            shifted, s = draw()
            assert 0 < s["shadowPixels"] <= 3*step["shadowPixels"], s
            assert (shifted == first) == (x == -2)
            be.loadLighting(str(settings))
            compare(shifted, draw()[0])
            assert draw()[1]["shadowPixels"] == 0
    be.camera.pitch(0)
    be.camera.pos(0, 0, 5)


def scrolling_shadows(settings):
    """Check both seams, reversals, moving casters and depth recentering."""
    floor = be.loadModel("cube", pos=(0, -.7, 0), scale=(45,.3,45))
    block = be.loadModel("cube", color=(245,125,70))
    other = be.loadModel("sphere", pos=(-1,.2,-.8))
    size = 256

    def draw(x, z, moved):
        be.camera.pos(x, 2, z)
        floor.render()
        block.pos(.6 if moved else -.6, 0, 0)
        block.render()
        if not moved:
            other.render()
        return capture()

    be.camera.pitch(20)
    for indirect in (0, .55):
        settings.write_text(f"shadow_size={size}\nshadow_distance=8\nsun_direction=0 1 0\nindirect={indirect}")
        be.loadLighting(str(settings))
        draw(0, 5, False)
        for x,z in ((.25,5), (-.5,5.25), (.25,4.75), (0,5)):
            draw(x, z, False)
            moved, s = draw(x+.125, z-.125, True)
            assert 0 < s["shadowPixels"] < size*size//3, s
            same, s = draw(x+.125, z-.125, True)
            assert same == moved and s["shadowPixels"] == 0, s
            be.loadLighting(str(settings))
            compare(moved, draw(x+.125, z-.125, True)[0])
        be.camera.pos(0, 5, 5)
        floor.render()
        block.render()
        _, s = capture()
        assert s["shadowPixels"] == size*size, s
    be.camera.pitch(0)
    be.camera.pos(0, 0, 5)


def hud(path):
    # Top-left-origin BGRA TGA with fractional alpha.
    path.write_bytes(bytes([0,0,2]+[0]*9+[2,0,2,0,32,40]+[37,100,248,170]*4))
    image = be.loadHud(str(path), pos=(37,32), size=(54,50))
    shapes = [be.loadHud("square", pos=(22,15), size=(75,60), color=(190,55,120)),
              be.loadHud("circle", pos=(46,22), size=(53,53), opacity=.4),
              be.loadHud("line", points=[(20,90),(125,35)], thickness=6, color=(45,178,245)),
              be.loadHud("polygon", points=[(35,86),(85,60),(133,90)], opacity=.7),
              be.loadHud("capsule", pos=(104,45), size=(48,21), rotation=28, pivot=(0,.5))]
    items = shapes + [image, image] + shapes[2:]
    for obj in items:
        obj.render()
    direct, s = capture()
    assert s["hudDraws"] == len(items), s
    be.renderHuds(items)
    explicit, s = capture()
    assert s["hudItems"] == len(items) and s["hudDraws"] == 3, s
    compare(direct, explicit)
    # A queued 2D overlay must be drawn before the following 3D model.
    cube = be.loadModel("cube", color=(233,172,25))
    for on in [False, True]:
        be.setHudBatching(on)
        shapes[0].render()
        cube.render()
        shapes[1].render()
        mixed, s = capture()
        assert s["hudDraws"] == 2, s
        if not on:
            ref = mixed
        else:
            compare(ref, mixed)
    for obj in items:
        obj.render()
    batched, s = capture()
    compare(direct, batched)
    assert s["hudDraws"] == 3, s
    positions=[(4,7),(40,23),(68,31),(130,66)]
    angles=[0,35,90,270]
    sizes=[(45,22),(36,37),(30,70),(21,28)]
    tints=[(255,124,52),(45,220,60),(241,80,90),(185,68,222)]
    opacity=[1,.6,.3,1]
    pivots=[(.5,.5),(0,0),(1,.5),(.2,.3)]
    be.setHudBatching(False)
    for obj in [image,shapes[0],shapes[2],shapes[3],shapes[4]]:
        def state():
            return obj.pos(),obj.rotation(),obj.size(),obj.color(),obj.opacity(),obj.pivot()
        original=state()
        obj.renderInstances(positions,angles,sizes,tints,opacity,pivots=pivots)
        instanced, stats=capture()
        assert state()==original and stats["hudDraws"]==1 and stats["hudItems"]==4,stats
        for i,pos in enumerate(positions):
            obj.render(pos=pos,size=sizes[i],rotation=angles[i],color=tints[i],
                       opacity=opacity[i],pivot=pivots[i])
        compare(instanced,capture()[0])
        obj.render(pos=original[0],rotation=original[1],size=original[2],color=original[3],
                   opacity=original[4],pivot=original[5])
        capture()
    be.setHudBatching(True)
    image.render()
    image.unload()
    shapes[0].render(pos=(5,5), color=(255,0,0))
    shapes[0].render(pos=(100,5), color=(0,255,0))
    be.setHudBatching(False)
    data, s = capture()
    assert s["hudDraws"] == 2, s
    row = data[100*W*4:101*W*4]
    assert row[10*4] == 255 and row[110*4+1] == 255
    sprite=be.loadHud("square",size=(15,10),pos=(3,2))
    sprite.addPhysics("static")
    sprite.renderInstances([])
    for opts in (dict(rotations=[0]),dict(rotations=[0,361]),dict(scales=[(1,1),(0,1)]),
                 dict(sizes=[(1,2)]*2,scales=[(1,1)]*2),dict(opacities=[1,float("nan")])):
        try: sprite.renderInstances([(0,0),(20,5)],**opts)
        except ValueError: pass
        else: raise AssertionError(opts)
    sprite.renderInstances([(4,5),(-500,1),(50,7)],scales=[(2,1)]*3)
    _,s=capture()
    assert s["hudDraws"]==1 and s["hudItems"]==2 and sprite.pos()==(3,2) and sprite.hasPhysics(),s
    sprite.renderInstances([(5,5)]*4097)
    _,s=capture()
    assert s["hudDraws"]==2 and s["hudItems"]==4097,s
    print("HUD_INSTANCES_OK")
    be.renderHuds([shapes[1]] * 4097)
    _, s = capture()
    assert s["hudDraws"] == 2 and s["hudItems"] == 4097, s


def layer_pixels():
    be.setLighting(False)
    cube=be.loadModel("cube",color=(255,0,0))
    cube.layer("world")
    be.camera.pos(0,0,4)
    be.camera.yaw(0)
    be.camera.pitch(0)

    def paint(layer,color):
        panel=be.loadHud("square",(0,0),(W,H),color=color)
        panel.layer(layer)
        panel.render()

    def center(expected):
        be.renderScene()
        rgba=(ctypes.c_ubyte*4)()
        gl.glReadPixels(W//2,H//2,1,1,0x1908,0x1401,rgba)
        assert gl.glGetError()==0
        assert tuple(rgba[:3])==expected, list(rgba)
        be.flip()

    red,green,blue,yellow=(255,0,0),(0,255,0),(0,0,255),(255,255,0)
    for expected in (yellow,green,red,blue):
        if expected==yellow:
            paint("overlay",yellow)
        if expected in (yellow,green):
            paint("hud",green)
        if expected!=blue:
            cube.render()
        paint("background",blue)
        center(expected)
    cells=cube.staticInstances([(0,0,0)],[(0,35,0)])
    cells.render()
    center(red)
    cube.renderInstances([(0,0,0),(1,0,0)])
    center(red)
    cells.render()
    center(red)
    print("HANA_LAYER_PIXELS_OK")


if __name__ == "__main__":
    be.start(W, H)
    try:
        be.setFPS(0)
        be.windowColor((0, 0, 0))
        be.camera.pos(0, 0, 5)
        be.camera.yaw(0)
        be.camera.pitch(0)
        be.camera.fov(60)
        with tempfile.TemporaryDirectory() as folder:
            cutouts(Path(folder))
            instances(Path(folder)/"light.txt")
            skin(Path(folder)/"test.gltf")
            animated_shadows(Path(folder)/"light.txt")
            fixed_camera_motion(Path(folder)/"light.txt")
            scrolling_shadows(Path(folder)/"light.txt")
            hud(Path(folder)/"tile.tga")
            layer_pixels()
    finally:
        be.quit()
    print("BATCH_OK", sys.version.split()[0])
