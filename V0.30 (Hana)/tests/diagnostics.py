"""TRE diagnostics, invalid calls, recovery and UTF-8 asset names on both systems."""
from pathlib import Path
import shutil
import sys
import tempfile
import time
import wave

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "Compilations"))
import tre


def expect(kind, hints, function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except kind as error:
        message = str(error)
        assert "TRE" in message and all(part in message for part in hints), message
        assert "incompatible function arguments" not in message and "bad_cast" not in message
        return
    raise AssertionError(function)


expect(TypeError, ["start", "width", "str"], tre.start, "640", 480)
expect(RuntimeError, ["start"], tre.loadModel, "cube")
expect(TypeError, ["loadSound", "str"], tre.loadSound, 123)
expect(TypeError, ["playSound", "loadSound"], tre.playSound, "jump.wav")
tre.start(160, 128)
tre.setFPS(0)
expect(TypeError, ["loadModel", "pos", "three"], tre.loadModel, "cube", pos=(1, 2))
expect(TypeError, ["loadHud", "size"], tre.loadHud, "square", size=4)
expect(TypeError, ["loadModel", "scale"], tre.loadModel, "cube", scale=(1, 2))
expect(ValueError, ["loadModel", "pos[2]"], tre.loadModel, "cube", pos=(0, 0, float("nan")))
expect(RuntimeError, ["loadModel", "missing.glb"], tre.loadModel, "missing.glb")
m = tre.loadModel("cube")
expect(TypeError, ["scale", "three"], m.scale, [3, 4])
assert m.scale() == (1, 1, 1)
expect(TypeError, ["model.pos()", "three"], m.pos, (0, 4))
expect(TypeError, ["model.rotation()", "three"], m.rotation, (90,))
expect(TypeError, ["camera.pos()", "three"], tre.camera.pos, [1, 2])
expect(TypeError, ["loadModel", "scale"], tre.loadModel, "cube", scale=None)
hud = tre.loadHud("square", size=(15, 20))
expect(TypeError, ["hud.size()", "two"], hud.size, (12, 13, 14))
expect(TypeError, ["hud.pos()", "two"], hud.pos, (1,))
assert hud.size() == (15, 20)
expect(RuntimeError, ["model.addPhysics"], m.velocity)
expect(RuntimeError, ["hud.addPhysics"], hud.velocity)
expect(ValueError, ["windowSize", "16384"], tre.windowSize, 0, 1)
expect(ValueError, ["windowOpacity", "0..1"], tre.windowOpacity, 1.1)
expect(ValueError, ["setMasterVolume", "1.0"], tre.setMasterVolume, 2.)
expect(ValueError, ["setFPS"], tre.setFPS, float("nan"))
for value in (0, -1, 0.1, float("nan"), float("inf"), -float("inf")):
    expect(ValueError, ["setRenderDepth", "0.1"], tre.setRenderDepth, value)
for value in (True, "10000", (1,2)):
    expect(TypeError, ["setRenderDepth", "real number"], tre.setRenderDepth, value)
expect(ValueError, ["stepPhysics2D"], tre.stepPhysics2D, -1)
expect(ValueError, ["stepPhysics"], tre.stepPhysics, float("nan"))
expect(ValueError, ["renderInstances"], m.renderInstances, [(0,0,0)], rotations=[])
expect(ValueError, ["renderInstances"], hud.renderInstances, [(0,0)], rotations=[])
assert tre.running() and not m.hasPhysics() and not hud.hasPhysics()
assert m.pos() == m.rotation() == (0, 0, 0)
m.pos((1, 2, 3))
assert m.pos() == (1, 2, 3)
expect(ValueError, ["addPhysics", "collider"], m.addPhysics, collider="triangle")
expect(ValueError, ["animations()"], m.playAnimation, "missing")
expect(TypeError, ["frames[1]", "pos"], m.addAnimation, "walk",
       [{"time": 0, "pos": [0, 0, 0]}, {"time": 1, "pos": [1, 2]}])
assert not m.hasPhysics() and not m.animations()
with tempfile.TemporaryDirectory() as folder:
    base = Path(folder) / "São Paulo 雨"
    base.mkdir()
    obj, gltf, img, wav, cfg = [base / ("ação." + ext) for ext in ("obj", "gltf", "png", "wav", "txt")]
    shutil.copyfile(root / "Scout.gltf", gltf)
    shutil.copyfile(root / "src" / "tre-icon.png", img)
    obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    cfg.write_text("shadow_size=512\n")
    with wave.open(str(wav), "wb") as stream:
        stream.setparams((1, 2, 8000, 0, "NONE", ""))
        stream.writeframes(bytes(1600))
    tre.loadLighting(str(cfg))
    assert tre.loadSound(str(wav)).duration() > 0
    tre.loadModel(str(obj), str(img)).render()
    actor = tre.loadModel(str(gltf))
    actor.playAnimation("Wave")
    actor.render()
    tre.loadHud(str(img)).render()
    tre.flip()
tre.flip()
tre.setFPS(100)
started = time.perf_counter()
for _ in range(8):
    tre.flip()
assert time.perf_counter() - started >= .065
tre.setFPS(0)
tre.quit()
print("DIAGNOSTICS_OK", sys.version.split()[0])

# Discover new functions on every run, counting inherited methods once.
# An unexpected keyword must fail before any resource or window is touched.
def public_api(module):
    scopes = [module] + [v for k, v in vars(module).items()
                         if not k.startswith("_") and isinstance(v, type)]
    return {f.__qualname__: f for scope in scopes for k, f in vars(scope).items()
            if not k.startswith("_") and callable(f) and not isinstance(f, type)}


functions = public_api(tre)
for qualified, function in functions.items():
    if hasattr(function, "__code__"):
        try:
            function(tre_unknown_option=object())
        except TypeError as error:
            assert "tre_unknown_option" in str(error)
        else:
            raise AssertionError(qualified)
    else:
        expect(TypeError, [qualified, "tre_unknown_option"], function, tre_unknown_option=object())
assert not tre.running()
print("API_ERRORS_OK", sys.version.split()[0], len(functions))
