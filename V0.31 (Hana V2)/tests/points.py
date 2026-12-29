"""Direction queries and near-field shadows under camera motion."""
import ctypes
import math
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
import tre as be

gl = ctypes.CDLL("opengl32.dll" if sys.platform == "win32" else "libGL.so.1")


def reset():
    be.camera.pos(0, 0, 5)
    be.camera.yaw(0)
    be.camera.pitch(0)
    be.camera.fov(60)


def points():
    def near(actual, expected):
        assert isinstance(actual, tuple) and math.dist(actual, expected) < 1e-8, (actual, expected)

    reset()
    c = be.camera
    near(c.point(5), (0, 0, 0))
    near(c.point(-2), (0, 0, 7))
    near(c.point(3, yaw=450), (3, 0, 5))
    near(c.point(3, pitch=-90), (0, 3, 5))
    c.pos(1, 2, 3)
    c.yaw(90)
    c.pitch(30)
    near(c.point(distance=2), (1 + math.sqrt(3), 1, 3))
    near(c.point(2, 90, 0), (1, 2, 5))
    near(c.point(2, pitch=-30), (3, 2, 3))
    assert (c.pos(), c.yaw(), c.pitch()) == ((1, 2, 3), 90, 30)

    pos = (5, 3, -2)
    m = be.loadModel("cube", pos=pos, rotation=(37, 131, 244), scale=(2, 3, 4))
    x, y, z = m.axes()
    near(m.point(0), pos)
    near(m.point(2, yaw=90), tuple(a + 2*b for a, b in zip(pos, x)))
    near(m.point(2, pitch=-90), tuple(a + 2*b for a, b in zip(pos, y)))
    target = m.point(2)
    near(target, tuple(a - 2*b for a, b in zip(pos, z)))
    assert m.pos() == pos
    m.move(z=-2)
    near(m.pos(), target)
    for source in (m, c):
        for args, error in [((True,), TypeError), (("x",), TypeError), ((math.inf,), ValueError),
                            ((1, math.nan), ValueError), ((1, 0, -math.inf), ValueError)]:
            try:
                source.point(*args)
            except error as exc:
                assert "TRE point()" in str(exc), exc
            else:
                raise AssertionError(args)
    print("POINTS_OK")


def shadows(settings):
    wall = be.loadModel("plane", scale=16, color=(160, 160, 160))
    cube = be.loadModel("cube", pos=(1.2, 0, 1.2))

    def sample():
        be.renderScene()
        rgba = (ctypes.c_ubyte * 4)()
        gl.glReadPixels(80, 60, 1, 1, 0x1908, 0x1401, rgba)
        assert gl.glGetError() == 0
        stats = be.renderStats()
        be.flip()
        return rgba[0], stats["shadowPixels"]

    for indirect in (0, .55):
        reset()
        settings.write_text("sun_direction=1 0 1\nshadow_distance=8\nshadow_size=512\n"
                            f"ambient=.12\nspecular=0\nindirect={indirect}\n")
        be.loadLighting(str(settings))
        wall.render()
        lit, _ = sample()
        for a, b in ((cube, wall), (wall, cube)):
            reset()
            a.render()
            b.render()
            dark, _ = sample()
            assert lit > dark + 40, (lit, dark)
            for angle in (2, 0, 2, 0):
                a.render()
                be.camera.yaw(angle)
                b.render()
                value, pixels = sample()
                assert abs(value - dark) <= 2 and pixels == 0, (value, dark, pixels)
            for x in (.05, 0, -.05, 0):
                a.render()
                be.camera.pos(x, 0, 5)
                b.render()
                value, _ = sample()
                assert abs(value - dark) <= 2, (value, dark)
        # The pending camera edit must become visible in the next batch.
        cube.render()
        be.camera.yaw(90)
        wall.render()
        assert abs(sample()[0] - dark) <= 2
        wall.render()
        assert sample()[0] == 0
        reset()
        for pos, expected in [((3.4, 0, 3.4), dark), ((100, 0, 0), lit), ((1.2, 0, 1.2), dark)]:
            cube.pos(pos)
            cube.render()
            wall.render()
            value, _ = sample()
            assert abs(value - expected) <= 2, (value, expected)
    print("CAMERA_SHADOW_OK")


if __name__ == "__main__":
    be.start(161, 121)
    be.setFPS(0)
    be.windowColor((0, 0, 0))
    points()
    with tempfile.TemporaryDirectory() as folder:
        shadows(Path(folder) / "light.txt")
    be.quit()
