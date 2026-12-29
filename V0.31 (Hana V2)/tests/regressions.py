"""Per-model lighting, lifetime, input validation and accelerated contact."""
import ctypes
import math
from pathlib import Path
import sys
import struct
import zlib
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Compilations"))
import tre as be

gl = ctypes.CDLL("opengl32.dll" if sys.platform == "win32" else "libGL.so.1")


def reject(call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError((call, args, kwargs))


def illumination(settings):
    settings.write_text("sun_intensity=0\nambient=0\nspecular=0\nindirect=0\nshadow_size=256\n")
    be.loadLighting(str(settings))
    color = (200, 80, 40)
    left = be.loadModel("cube", pos=(-1,0,0), lit=False, castShadow=False,
                        receiveShadow=False, color=color)
    right = be.loadModel("cube", pos=(1,0,0), color=color, castShadow=False)
    same = be.loadModel("cube", color=color, castShadow=False)

    def samples():
        be.renderScene()
        pixels = []
        for x in (58, 96, 134):
            rgba = (ctypes.c_ubyte * 4)()
            gl.glReadPixels(x, 64, 1, 1, 0x1908, 0x1401, rgba)
            pixels.append(tuple(rgba[:3]))
        assert gl.glGetError() == 0
        be.flip()
        return pixels

    black = (0, 0, 0)
    left.render()
    same.render()
    right.render()
    assert samples() == [color, black, black]
    assert be.renderStats()["instancedDraws"] == 1

    left.lighting(True)
    right.lighting(False)
    left.render()
    same.render()
    right.render()
    assert samples() == [black, black, color]

    # A queued draw keeps its settings even if the same object changes later.
    same.render()
    same.lighting(False)
    same.renderInstances([(-1,0,0), (1,0,0)])
    same.lighting(True)
    assert samples() == [color, black, color]
    assert be.renderStats()["instancedDraws"] == 1
    print("MODEL_LIGHTING_OK")


def filtering(folder):
    # A magnified red/blue boundary must contain no purple with nearest sampling.
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data)))

    image = folder / "edge.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" +
                      chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 1, 8, 6, 0, 0, 0)) +
                      chunk(b"IDAT", zlib.compress(bytes([0, 255,0,0,255, 0,0,255,255]))) +
                      chunk(b"IEND", b""))

    def check_pair():
        be.renderScene()
        row = (ctypes.c_ubyte * (192*4))()
        gl.glReadPixels(0, 64, 192, 1, 0x1908, 0x1401, row)
        assert gl.glGetError() == 0
        assert tuple(row[47*4:49*4]) == (255,0,0,255, 0,0,255,255), row[47*4:49*4]
        assert 100 < row[143*4] < 155 and 100 < row[143*4+2] < 155
        be.flip()

    assert be.smoothing()
    sprite = be.loadHud(str(image), size=(96,128), smooth=False)
    inherited = be.loadHud(str(image), size=(96,128))
    assert inherited.smooth() and not sprite.smooth()
    for batch in (False, True):
        be.setHudBatching(batch)
        sprite.smooth(False)
        sprite.render(pos=(0,0))
        sprite.smooth(True)
        sprite.render(pos=(96,0))
        check_pair()
        be.setSmoothing(False)
        assert not inherited.smooth() and sprite.smooth()
        be.renderHuds([inherited, sprite])
        check_pair()
        sprite.smooth(None)
        assert not sprite.smooth()
        be.setSmoothing(True)
        assert sprite.smooth()
    be.setHudBatching(False)

    plane = be.loadModel(texture=str(image), pos=(-1.3,0,0), lit=False, smooth=False)
    plane.render()
    plane.smooth(True)
    plane.pos(1.3,0,0)
    plane.render()
    check_pair()
    plane.smooth(None)
    be.setSmoothing(False)
    assert not plane.smooth()
    plane.renderInstances([(-1.3,0,0)])
    be.setSmoothing(True)
    plane.renderInstances([(1.3,0,0)])
    check_pair()

    # The light pass must see changed cutouts and reflected colors once.
    plane.pos(0,0,0)
    plane.lighting(True)
    for smooth, redraw in [(True, True), (True, False), (False, True), (False, False)]:
        plane.smooth(smooth)
        plane.render()
        be.flip()
        assert bool(be.renderStats()["shadowPixels"]) == redraw
    print("FILTERING_OK")


def lifecycle():
    for obj in [be.loadModel("cube"), be.loadHud("square")]:
        obj.unload()
        for size, color in [((192, 128), (23, 151, 17)), ((128, 96), (8, 50, 97))]:
            be.windowColor(color)
            be.setResolution(*size)
            obj.render()
            rgba = (ctypes.c_ubyte * 4)()
            gl.glReadPixels(64, 48, 1, 1, 0x1908, 0x1401, rgba)
            assert gl.glGetError() == 0 and tuple(rgba[:3]) == color
        be.setResolution()
    be.windowColor((0,0,0))
    model = be.loadModel("cube")
    model.render()
    model.unload()
    model.render()
    try:
        be.setResolution(128, 96)
    except RuntimeError:
        pass
    else:
        raise AssertionError("Unloading must not discard queued draws")
    be.renderScene()
    assert be.renderStats()["draws3D"] > 0
    be.flip()


def inputs(folder):
    nan, inf = math.nan, math.inf
    obj = be.loadModel("cube")
    hud = be.loadHud("square")
    obj.addPhysics(gravity=False)
    for v in (nan, inf, -inf):
        reject(be.camera.pos, (1, v, 0))
        reject(be.loadModel, "cube", pos=(0, 0, v))
        reject(obj.pos, v, 0, 0)
        reject(obj.move, 1, 0, v)
        reject(obj.scale, 2, v, 1)
        reject(obj.scale, (3, 1, v))
        reject(hud.move, 5, v)
        reject(hud.size, (20,v))
        reject(hud.size, v, 20)
        reject(hud.opacity, v)
        reject(hud.render, pos=(3,4), opacity=v)
        reject(be.loadHud, "circle", pos=(0,v))
    assert obj.pos() == (0,0,0) and obj.scale() == (1,1,1)
    assert be.camera.pos() == (0,0,3)
    assert hud.pos() == (0,0) and hud.opacity() == 1
    be.stepPhysics(1/120)
    obj.unload()
    reject(be.camera.fov, 179.99999999)
    reject(be.camera.fov, 1e-48)
    assert be.camera.fov() == 60
    reject(be.setFPS, 1e-300)
    path = folder/"sample.obj"
    path.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    reject(be.loadModel, str(path)+"\0extra.obj")
    reject(be.loadLighting, str(folder/"lights.txt")+"\0extra")
    reject(be.loadHud, str(folder/"fake.tga")+"\0extra")


def movement():
    def near(a, b):
        assert math.dist(a, b) < 1e-9, (a,b)

    m = be.loadModel("cube", pos=(3,4,5), scale=(2,3,4))
    assert m.axes() == ((1,0,0),(0,1,0),(0,0,1))
    m.rotate(y=90)
    near(m.pos(), (3,4,5))
    near(m.axes()[0], (0,0,-1))
    m.move(z=2)
    near(m.pos(), (5,4,5))
    m.move(z=-2, local=False)
    near(m.pos(), (5,4,3))
    m.pos(1,2,3)
    for angle, step, expected in [((90,0,0),(0,1,0),(0,0,1)),
                                  ((0,0,90),(1,0,0),(0,1,0)),
                                  ((90,90,0),(0,1,0),(1,0,0))]:
        m.rotation(angle)
        m.pos(0,0,0)
        m.move(*step)
        near(m.pos(), expected)
    m.rotation(37,131,244)
    x,y,z = m.axes()
    for axis in (x,y,z):
        assert math.isclose(math.hypot(*axis),1)
    for a,b in ((x,y),(y,z),(x,z)):
        assert abs(sum(i*j for i,j in zip(a,b))) < 1e-9
    m.pos(0,0,0)
    m.move(1,2,3)
    near(m.pos(),tuple(x[i]+2*y[i]+3*z[i] for i in range(3)))
    previous = m.pos()
    reject(m.move, x=math.inf, perSecond=True)
    assert previous == m.pos()
    m.addPhysics(gravity=False)
    m.pos(0,0,0)
    m.rotation(0,90,0)
    elapsed = 0
    for _ in range(6):
        be.flip()
        elapsed += be.deltaTime()
        m.move(z=4, perSecond=True)
        m.move(y=1, local=False, perSecond=True)
    near(m.pos(), (4*elapsed, elapsed, 0))
    obstacle = be.loadModel("cube",pos=(4*elapsed+2.3,elapsed,0))
    obstacle.addPhysics("static")
    assert m.collidesWith(obstacle)
    m.rotation(0,0,0)
    assert not m.collidesWith(obstacle)


def acceleration():
    floor = be.loadModel("cube", scale=(1,.01,1))
    floor.addPhysics("static")
    for kind in ("cube", "sphere"):
        body = be.loadModel(kind, pos=(0,.04,0), scale=.02)
        body.addPhysics(gravity=False)
        body.force((0,-2304,0))
        be.stepPhysics(1/120)
        assert math.isclose(body.pos()[1], .015, abs_tol=1e-6), body.pos()
        assert body.isGrounded() and body.velocity() == (0,0,0)
        body.unload()


if __name__ == "__main__":
    assert not be.running()
    be.setFPS(0)
    be.start(192, 128)
    try:
        be.setPhysicsAuto(False)
        be.windowColor((0,0,0))
        be.camera.pos(0,0,3)
        be.camera.pitch(0)
        be.camera.yaw(0)
        be.camera.fov(60)
        with tempfile.TemporaryDirectory() as d:
            illumination(Path(d)/"lights.txt")
            lifecycle()
            inputs(Path(d))
            acceleration()
            movement()
            filtering(Path(d))
    finally:
        be.quit()
    assert not be.running()
    print("REGRESSIONS_OK", sys.version.split()[0])
