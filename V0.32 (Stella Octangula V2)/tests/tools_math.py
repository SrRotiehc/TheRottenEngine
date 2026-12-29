"""Deterministic RNG, math and local-only diagnostics."""
import json
import math
import random
from pathlib import Path
from tempfile import TemporaryDirectory
import sys


def verify(e, call=lambda f,*args,**kw: f(*args,**kw)):
    global_state = random.getstate()
    rng = call(e.createRandom, 0)
    other = call(e.createRandom, 0)
    # Published SplitMix64 sequence for zero initial state (integer-defined).
    assert call(rng.random) == (0xE220A8397B1DCDAF >> 11) / 2**53
    assert other.random() == (0xE220A8397B1DCDAF >> 11) / 2**53
    assert rng.random() == (0x6E789E6AA1B965F4 >> 11) / 2**53
    assert rng.state() == "TRE-RNG1:3c6ef372fe94f82a"
    assert 5 <= call(rng.randint, 5, 10) <= 10
    big = 1 << 120
    assert -big <= rng.randint(-big, big) <= big
    assert -2.5 <= call(rng.uniform, -2.5, .5) <= .5
    assert call(rng.choice, "abc") in "abc"
    values = [1,2,3,4,5]
    assert sorted(call(rng.shuffle, values)) == values == [1,2,3,4,5]
    # One stream cannot advance another stream or Python's global RNG.
    assert other.state() == "TRE-RNG1:9e3779b97f4a7c15"
    token = call(rng.state)
    with TemporaryDirectory() as directory:
        path = Path(directory) / "rng.json"
        e.saveGame(path, {"rng": token})
        replay = [rng.randint(-50,50), rng.random(), rng.shuffle(values)]
        call(other.restore, e.loadGame(path)["rng"])
        assert replay == [other.randint(-50,50), other.random(), other.shuffle(values)]
    assert random.getstate() == global_state

    assert call(e.vectorDot, (1,2,3), (4,5,6)) == 32
    assert call(e.vectorCross, (1,0,0), (0,1,0)) == (0,0,1)
    assert call(e.vectorLength, (3,4)) == 5
    assert call(e.vectorNormalize, (0,3,4)) == (0,.6,.8)
    assert abs(math.hypot(*e.vectorNormalize((1e308,1e308)))-1) < 1e-15
    assert call(e.vectorDistance, (3,4), (0,0)) == 5
    assert call(e.clamp, 10, 0, 3) == 3
    # Advance the same clock that flip() updates, without sleeping.
    saved=e._progress_time
    try:
        for fps in (30,60,144,200):
            e._progress_time=0.0
            ramp=call(e.gradualAdd,255,51)
            down=e.gradualAdd(-10,2)
            assert ramp()==0 and down()==0 and e.gradualAdd(0,5)()==0
            total=30
            for frame in range(1,5*fps+1):
                e._progress_time+=1/fps
                assert abs(ramp()-51*frame/fps)<1e-8
                total+=ramp(increment=True)
                assert ramp(increment=True)==0 and ramp()==ramp()
            assert ramp()==255 and down()==-10 and abs(total-285)<1e-8
            e._progress_time+=10
            assert ramp()==255 and ramp(increment=True)==0
        other=e.gradualAdd(7,2)
        e._progress_time+=12
        assert other()==7 and other(increment=True)==7
    finally:
        e._progress_time=saved
    assert call(e.smoothstep, 0, 1, .5) == .5
    assert e.smoothstep(-1e308,1e308,0) == .5
    assert call(e.remap, 5, 0, 10, 100, 200) == 150
    assert e.remap(0,-1e308,1e308,0,10) == 5
    assert e.remap(30,0,10,0,10) == 30

    noise = call(e.noise2D, -2.3, 1.25, 42)
    assert 0 <= noise <= 1
    assert noise == e.noise2D(-2.3,1.25,42)
    assert noise != e.noise2D(-2.3,1.25,43)
    assert abs(e.noise2D(-1-1e-5,3,42)-e.noise2D(-1+1e-5,3,42)) < 1e-10
    assert rng.state() != token
    current = rng.state()
    e.noise2D(1,2,0)
    assert rng.state() == current

    def fail(code, fn, *args):
        try:
            fn(*args)
        except Exception as error:
            assert error.tre_code == code, (repr(error),code)
        else:
            raise AssertionError(fn.__name__)
    fail("TRE-E001", e.createRandom, True)
    fail("TRE-E001", e.gradualAdd, True, 1)
    for speed in (0, -1, float("nan"), float("inf")):
        fail("TRE-E002", e.gradualAdd, 255, speed)
    fail("TRE-E002", e.gradualAdd, float("nan"), 10)
    fail("TRE-E002", rng.randint, 2, 1)
    fail("TRE-E004", rng.choice, [])
    fail("TRE-E002", rng.restore, "bad-state")
    assert rng.state() == current
    fail("TRE-E002", e.vectorDot, (1,2), (1,2,3))
    fail("TRE-E002", e.vectorCross, (1,2), (1,2))
    fail("TRE-E002", e.vectorNormalize, (0,0))
    fail("TRE-E002", e.vectorLength, (float("nan"),1))
    fail("TRE-E005", e.vectorDot, (1e308,0), (1e308,0))
    fail("TRE-E002", e.clamp, 0, 2, 1)
    fail("TRE-E002", e.smoothstep, 0, 0, 0)
    fail("TRE-E002", e.remap, 1, 0, 0, 1, 2)

    # Error messages (which may contain private filesystem paths) are not
    # included by default. Local JSON is identical to the returned object.
    private = RuntimeError("Cannot open /home/private/key")
    with TemporaryDirectory() as directory:
        path = Path(directory) / "bug.json"
        report = call(e.bugReport, path, description="repro", error=private)
        assert report == json.loads(path.read_text(encoding="utf-8"))
        assert report["schema"] == 1 and report["description"] == "repro"
        assert report["error"]["type"] == "RuntimeError"
        assert "/home/private" not in json.dumps(report)
        assert e.bugReport(error=private, includeErrorText=True)["error"]["message"] == str(private)
        assert "cwd" not in report and "environment" not in report
        fail("TRE-E002", e.bugReport, Path(directory) / "bad.txt")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "Compilations"))
    import tre
    verify(tre)
    tre.start(128,96)
    try:
        ramp=tre.gradualAdd(255,60)
        tre.setFPS(0)
        tre.flip()
        assert abs(ramp()-60*tre.deltaTime())<1e-6
        tre.pause(True)
        paused=ramp()
        tre.flip()
        assert ramp()==paused
        tre.pause(False)
        report = tre.bugReport()
        assert report["running"] and "renderStats" in report
        assert report["windowSize"] == [128,96]
    finally:
        tre.quit()
    print("TOOLS_MATH_OK", sys.version.split()[0])
