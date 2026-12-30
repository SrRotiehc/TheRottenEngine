"""Regression checks for script dispatch, temporal reconstruction and pacing."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from itertools import product
import time
import tre as be


def fails(kind, action, *args, **kwargs):
    try:
        action(*args, **kwargs)
    except kind as e:
        return e
    raise AssertionError(action)


def scripts(tmp):
    before = sys.path.copy()
    root = tmp / "game"
    (root / "actors").mkdir(parents=True)
    (root / "main.py").write_text("raise AssertionError('automatic execution')\n")
    (root / "common.py").write_text("value = []\n")
    (root / "actors" / "ball.py").write_text("""
from ..common import value
def start(game):
    value.append('B')
    game.shared['trace'].append('B')
def update(game, dt):
    assert dt >= 0
    game.shared['trace'].append('b')
    if game.shared.pop('replace', False):
        game.remove('hud')
        game.add('hud')
def render(game):
    game.shared['trace'].append('1')
def stop(game):
    game.shared['trace'].append('-B')
""")
    (root / "hud.py").write_text("""
from .common import value
def start(game):
    assert game.get('actors.ball').value is value
    game.shared['trace'].append('H')
def update(game, dt):
    game.shared['trace'].append('h')
def render(game):
    game.shared['trace'].append('2')
def stop(game):
    game.shared['trace'].append('-H')
""")
    (root / "fault.py").write_text("""
def update(game,dt): raise LookupError('game failure')
def stop(game): raise ValueError('stop failure')
""")
    trace = []
    shared = dict(trace=trace)
    pack = tmp / "example.tre"
    be.packProject(root, pack)
    with be.openProject(pack) as project:
        group = be.loadScripts(project, "actors/ball.py", "hud", shared=shared)
        other = be.loadScripts(root, "actors.ball", shared=dict(trace=[]), persistent=True)
        assert group.get("actors.ball").value is not other.get("actors.ball").value
        prefix = group.get("hud").__package__
        fails(ValueError, group.add, "hud.py")
        fails(ValueError, group.add, "../hud")
        fails(ModuleNotFoundError, be.loadScripts, root, "missing")
        be.flip()
        assert "".join(trace) == "BHbh12", trace
        trace.clear()
        group.enable("hud", False)
        be.flip()
        assert "".join(trace) == "b1", trace
        trace.clear()
        group.enable("hud")
        be.pause(True)
        be.flip()
        be.pause(False)
        assert "".join(trace) == "12", trace
        trace.clear()
        shared["replace"] = True
        be.flip()
        assert "".join(trace) == "b-H1", trace
        trace.clear()
        be.flip()
        assert "".join(trace) == "Hbh12", trace
        be.setScene(lambda: None)
        assert trace[-2:] == ["-H", "-B"]
        assert not any(m == prefix or m.startswith(prefix + ".") for m in sys.modules)
        fails(RuntimeError, group.add, "hud")
        other.shared["trace"].clear()
        be.flip()
        assert other.shared["trace"] == ["b","1"]
        other.close()
        other.close()
    group = be.loadScripts(root, "actors.ball", "fault", shared=shared)
    exc = fails(LookupError, be.flip)
    assert "fault.update" in exc.__notes__[-1]
    fails(ValueError, group.close)
    assert trace[-1] == "-B"
    assert sys.path == before
    assert not any(name.startswith("_tre_scripts_") for name in sys.modules)
    be.flip()


def events(root):
    (root / "sender.py").write_text("""
def update(g, dt):
    g.shared['log'].append('update')
    g.emit('hit', 5)
def render(g):
    g.shared['log'].append('render')
""")
    (root / "listener.py").write_text("""
def on_event(g, name, data):
    g.shared['log'].append((name, data))
    if name == 'hit':
        g.emit('deferred')
        g.shared['other'].emit('external')
    if name == 'remove':
        g.remove('sender')
    if name == 'fault':
        raise LookupError('event failure')
""")
    a = be.loadScripts(root, "sender", "listener", shared={"log": []})
    b = be.loadScripts(root, "listener", shared={"log": []})
    a.shared["other"] = b
    fails(TypeError, a.emit, None)
    fails(ValueError, a.emit, " ")
    a.emit("before")
    b.emit("local", 42)
    be.flip()
    assert a.shared["log"] == ["update", ("before", None), ("hit", 5), "render"]
    assert b.shared["log"] == [("local", 42)]
    a.shared["log"].clear()
    be.pause(True)
    a.emit("remove")
    be.flip()
    assert a.shared["log"] == [("deferred", None), ("remove", None)]
    assert b.shared["log"][-1] == ("external", None)
    be.pause(False)
    a.enable("listener", False)
    a.emit("ignored")
    be.flip()
    a.enable("listener")
    a.emit("fault")
    error = fails(LookupError, be.flip)
    assert "listener.on_event" in error.__notes__[-1]
    assert len(a.shared["log"]) == 3
    a.close()
    b.close()
    fails(RuntimeError, a.emit, "closed")


def presentation(tmp):
    # One scene update per flip, independent of how many swaps are requested.
    (tmp / "ticks.py").write_text("""
def update(game,dt):
    game.shared['ticks'] += 1
    game.emit('tick')
def on_event(game, name, data):
    if name == 'tick': game.shared['events'] += 1
def render(game): game.shared['renders'] += 1
def stop(game): game.shared['closed'] = True
""")
    counts = dict(ticks=0, renders=0, events=0)
    be.loadScripts(tmp, "ticks", shared=counts)
    be.setResolution(63, 47)
    be.setUpscaling("temporal")
    total = 0
    for mode, n in product(("pyramid", "cascade"), (2,3,4)):
        be.setFrameInterpolation(True, mode=mode, multiplier=n, cut=True)
        be.flip()
        assert be.renderStats()["historyResets"] == 1
        be.flip()
        info = be.renderStats()
        total += 2
        assert counts["events"] == counts["ticks"] == counts["renders"] == total
        assert info["interpolatedFrames"] == n-1 and info["motionPasses"] == (4 if mode == "cascade" else 3), info
        assert info["temporalFrames"] == 1 and info["skippedFrames"] == 0
        assert info["frameGenMs"] >= 0 and info["framePacingMs"] == 0
    for n in (0,1,5):
        fails(ValueError, be.setFrameInterpolation, True, multiplier=n)
    be.camera.yaw(90)
    be.flip()
    assert be.renderStats()["interpolatedFrames"] == 0
    be.setUpscaling()
    be.setResolution()
    be.setFrameInterpolation(True, mode="blend")
    be.flip()
    be.flip()
    be.setFPS(30)
    for _ in range(12):
        be.flip()
        info = be.renderStats()
        assert len(info["presentIntervalsMs"]) == info["interpolatedFrames"] + 1
        assert info["interpolatedFrames"] + info["skippedFrames"] == 1
    assert info["presentFPS"] >= info["realFPS"] > 0
    time.sleep(.05)
    be.flip()
    info = be.renderStats()
    assert info["skippedFrames"] == 1 and not info["interpolatedFrames"], info
    be.setFPS(0)
    be.setFrameInterpolation(False)
    be.flip()
    assert be.renderStats()["interpolatedFrames"] == 0
    return counts


def combined():
    # Exercise the multi-file ball scene with a shared field across frame gen
    # and temporal upscaling, regardless of the interpolation multiplier.
    be.setFPS(0)
    be.setResolution(160,90)
    be.setUpscaling("temporal")
    be.setRayTracing(True,backend="gpu",reflectivity=.25)
    root = Path(__file__).resolve().parents[1]/"tools/examples/scripts"
    print("TRE_STELLA_RENDERER", be.gpuName(), flush=True)
    group = be.loadScripts(root,"world","actors.player","follow")
    real = 0
    for mode, multiplier in (("blend",2),("guarded",3),("flow",4),("pyramid",2),("cascade",4)):
        print("TRE_STELLA_COMBINED", mode, multiplier, flush=True)
        be.setFrameInterpolation(True,mode=mode,multiplier=multiplier,cut=True)
        for i in range(4):
            be.flip()
            real += 1
            stats = be.renderStats()
            passes = {"pyramid":3, "cascade":4}.get(mode,1)
            assert stats["motionPasses"] == (passes if i else 0), stats
            assert stats["interpolatedFrames"] == (multiplier-1 if i else 0), stats
            assert stats["temporalFrames"] == int(i>0), stats
            assert be.rayTracingInfo()["backend"] == "gpu"
            assert group.shared["ticks"] == real


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        be.start(128,96,"Stella Octangula V2")
        try:
            be.setFPS(0)
            scripts(Path(tmp))
            events(Path(tmp))
            counts = presentation(Path(tmp))
        finally:
            be.quit()
        assert counts["closed"]
    be.start(256,144,"Stella RT")
    try:
        combined()
    finally:
        be.quit()
    print("TRE_STELLA_OK")
