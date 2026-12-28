"""Trace ordinary render calls. Compare real pixels, not just counters."""
from pathlib import Path
import sys


def pixel(frame, x=None, y=None):
    w, h, data = frame
    start = 4 * ((y if y is not None else h // 2) * w + (x if x is not None else w // 2))
    return tuple(data[start:start+3])


def verify(b, backend="gpu"):
    b.startOffscreen(161, 121, driver="offscreen" if sys.platform.startswith("linux") else None)
    try:
        b.setFPS(0)
        b.setPhysicsAuto(False)
        b.camera.pos(0, 0, 0)
        b.camera.yaw(0)
        b.camera.pitch(0)
        b.camera.rotate(0, 0, free=False)
        b.camera.fov(60)
        b.windowColor((0, 0, 0))
        b.setShade((255, 255, 255))
        b.setLighting(True)
        assert not b.rayTracingInfo()["enabled"]
        for args in (dict(width=0), dict(height=-1), dict(bounces=3), dict(backend="no"),
                     dict(backend="cpu"), dict(reflectivity=float("nan"))):
            try:
                b.setRayTracing(True, **args)
            except (ValueError, RuntimeError):
                pass
            else:
                raise AssertionError(args)
            assert not b.rayTracingInfo()["enabled"]

        def draw(*objects):
            for obj in objects:
                obj.render()
            frame = b.captureFrame()
            b.flip()
            return frame

        def info():
            result = b.rayTracingInfo()
            assert result["enabled"] and not result["fallback"], result
            return result

        wall = b.loadModel("plane", pos=(0, 0, -5), scale=5, color=(180, 180, 180))
        lamp = b.loadModel("cube", pos=(0, 0, -4))
        b.lighting.direction(0, 0, 1)
        b.lighting.sunColor((255, 0, 0))
        b.lighting.intensity(1)
        b.lighting.ambient(0)
        b.lighting.specular(0)
        b.lighting.indirect(0)
        b.lighting.exposure(1)
        b.lighting.shadows(False)
        raster = pixel(draw(wall))
        b.setRayTracing(True, backend=backend, reflectivity=0)
        first = draw(wall)
        assert max(abs(a-c) for a,c in zip(raster, pixel(first))) <= 2, (raster, pixel(first))
        assert pixel(first)[0] > 150 and max(pixel(first)[1:]) == 0
        assert info()["width"] == 161 and info()["height"] == 121
        assert info()["backend"] in (backend, "rtx")
        assert draw(wall) == first
        assert info()["cacheHits"] == 1 and info()["dispatches"] == 1
        b.lighting.sunColor((0, 255, 0))
        assert pixel(draw(wall))[1] > 150
        # A side light puts the blocker shadow at x=-1 on the wall.
        b.lighting.direction(1, 0, 1)
        b.lighting.shadows(True)
        b.lighting.shadowStrength(1)
        blocker = b.loadModel("plane", pos=(0, 0, -4), scale=.6)
        px, py, _ = map(int, b.camera.worldToScreen((-1, 0, -5)))
        assert max(pixel(draw(wall, blocker), px, py)) < 4
        b.lighting.shadowStrength(0)
        assert pixel(draw(wall, blocker), px, py)[1] > 100
        b.lighting.shadows(False)
        b.lighting.direction(0, 0, -1)
        assert pixel(draw(wall)) == (0, 0, 0)
        b.lighting.skyColor((0, 0, 255))
        b.lighting.groundColor((0, 0, 255))
        b.lighting.ambient(1)
        assert pixel(draw(wall))[2] > 150
        b.lighting.exposure(.2)
        assert 0 < pixel(draw(wall))[2] < 130
        b.lighting.exposure(1)
        b.lighting.ambient(0)
        lamp.light(color=(255, 0, 0), radius=2)
        assert pixel(draw(wall))[0] > 100
        lamp.pos(6, 0, -4)
        assert pixel(draw(wall)) == (0, 0, 0)
        lamp.removeLight()
        b.setLighting(False)
        unlit = draw(wall)
        assert pixel(unlit) == (180, 180, 180)
        b.camera.pos(.5, 0, 0)
        assert draw(wall) != unlit
        b.camera.pos(0, 0, 0)
        assert info()["geometryUpdates"] == 2
        b.windowColor((5, 7, 9))
        assert pixel(draw(wall), 0, 0) == (5, 7, 9)
        b.setShade((255, 0, 0))
        assert pixel(draw(wall)) == (180, 0, 0)
        b.setShade((255, 255, 255))
        pane = b.loadModel("plane", pos=(0, 0, -3), scale=2, color=(0, 0, 255))
        pane.opacity(.5)
        r, g, blue = pixel(draw(wall, pane))
        assert 89 <= r <= 91 and 89 <= g <= 91 and blue > 200, (r, g, blue)
        count = info()["geometryUpdates"]
        pane.pos(4, 0, -3)
        assert pixel(draw(wall, pane)) == (180, 180, 180)
        assert info()["geometryUpdates"] == count + 1
        # A second object behind the camera remains visible through a mirror.
        wall.reflectivity(1)
        pane.opacity(1)
        pane.pos(0, 0, 2)
        assert pixel(draw(wall, pane)) == (0, 0, 255)
        wall.reflectivity(-1)
        assert pixel(draw(wall)) == (180, 180, 180)
        b.setResolution(320, 180)
        hud = b.loadHud("square", pos=(0, 0), size=(21, 21), color=(210, 90, 30), transparent=False)
        b.setHudBatching(True)
        for width in (None, 128, None):
            b.setRayTracing(True, backend=backend, reflectivity=0, width=width)
            image = draw(wall, hud)
            assert (info()["width"], info()["height"]) == ((128, 72) if width else (320, 180))
            assert pixel(image, 8, 8) == (210, 90, 30)
            assert pixel(image, 319, 179) == (5, 7, 9)
        b.camera.filter("invert")
        assert abs(pixel(draw(wall))[0] - 75) <= 2
        b.camera.resetEffects()
        wall.renderInstances([(0, 0, -5)])
        assert pixel(b.captureFrame()) == (180, 180, 180)
        b.flip()
        base = b.loadModel("cube", pos=(0, 0, -4), lit=False)
        instances = base.staticInstances([(0, 0, -5)], colors=[(15, 44, 170)])
        assert pixel(draw(instances)) == (15, 44, 170)
        instances.update(0, (12, 0, -5))
        assert pixel(draw(instances)) == (5, 7, 9)
        group = base.instances([(0, 0, -4)], colors=[(220, 83, 140)])
        assert pixel(draw(group)) == (220, 83, 140)
        previous = info()["cacheHits"]
        target = b.createRenderTarget(32, 32)
        target.capture(lambda: wall.render())
        assert pixel(draw(group)) == (220, 83, 140)
        assert info()["cacheHits"] == previous + 1
        # A raster-only material must preserve all draws and report the fallback.
        pane.pos(0, 0, -3)
        pane.texture(b.createImage(1, 1, bytes((255, 255, 255, 255))))
        assert pixel(draw(wall, pane))[2] > 200
        assert b.rayTracingInfo()["backend"] == "raster" and b.rayTracingInfo()["fallback"]
        assert pixel(draw(wall)) == (180, 180, 180)
        info()
        b.setRayTracing(False)
        assert pixel(draw(wall)) == (180, 180, 180)
        b.setRayTracing()
    finally:
        b.quit()
    assert not b.rayTracingInfo()["enabled"]
    print("GLOBAL_RAYS_OK", backend)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
    import tre
    verify(tre)
