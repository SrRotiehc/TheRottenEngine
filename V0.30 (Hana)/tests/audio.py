"""Exercise the real SDL callback without speakers or Python audio packages."""
from array import array
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import struct
import sys
import time
import wave

os.environ["SDL_AUDIODRIVER"] = "disk"
os.environ["SDL_DISKAUDIODELAY"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Compilations"))
import tre as be


def expect(error, func, *args):
    try:
        func(*args)
    except error as exc:
        assert str(exc)
    else:
        raise AssertionError((func, args))


def wait_until(test):
    deadline = time.monotonic() + 5
    while not test():
        assert time.monotonic() < deadline, "Audio callback timed out"
        time.sleep(0.002)


def output(root, name):
    if sys.platform == "win32":
        # SDL 2.32's disk driver reads two variables through one temporary
        # buffer on Windows. Use its default filename in a private directory.
        os.environ.pop("SDL_DISKAUDIOFILE", None)
        folder = root / name
        folder.mkdir()
        os.chdir(folder)
        return folder / "sdlaudio.raw"
    path = root / (name + ".raw")
    os.environ["SDL_DISKAUDIOFILE"] = str(path)
    return path


def advance(path):
    # Wait for several real output buffers, independently of the host speed.
    if sys.platform == "win32":
        # NTFS may defer file size updates until close. Check the captured
        # sample stream after quit(), including the exact gain transitions.
        time.sleep(0.18)
        return
    size = path.stat().st_size if path.exists() else 0
    wait_until(lambda: path.exists() and path.stat().st_size >= size + 32768)


def wav(root, name, frames, channels=2):
    path = root / name
    with wave.open(str(path), "wb") as file:
        file.setparams((channels, 2, 48000, 0, "NONE", ""))
        file.writeframes(frames)
    return be.loadSound(str(path))


def check_levels(root):
    sound = wav(root, "音.wav", struct.pack("<hh", 16384, -8192) * 997)
    assert abs(sound.duration() - 997 / 48000) < 1e-8
    path = output(root, "levels")
    first = be.playSound(sound, volume=0.5, loop=True)
    advance(path)
    be.setSoundVolume(first, 0.25)
    advance(path)
    be.pauseSound(first)
    assert not be.isSoundPlaying(first) and be.isSoundPaused(sound)
    advance(path)
    be.resumeSound(sound)
    advance(path)
    second = be.playSound(sound, 0.5, True)
    advance(path)
    be.setMasterVolume(0.5)
    assert be.getMasterVolume() == 0.5
    advance(path)
    be.pauseSound(second)
    assert be.isSoundPlaying(sound) and be.isSoundPaused(sound)
    advance(path)
    be.setSoundVolume(sound, 0)
    advance(path)
    be.stopSound(sound)
    assert not be.isSoundPaused(second) and not be.isSoundPlaying(first)
    be.quit()
    pcm = array("f", path.read_bytes())
    assert pcm and all(r == -0.5 * l for l, r in zip(pcm[::2], pcm[1::2]))
    levels = [gain for gain, _ in groupby(pcm[::2])]
    if levels[0] == 0:
        levels.pop(0)
    assert levels == [0.25, 0.125, 0, 0.125, 0.375, 0.1875, 0.0625, 0], levels
    print("AUDIO_LEVELS_OK", levels)


def check_spatial(root):
    # The left-only recording must be folded to mono before it is panned.
    sound = wav(root, "source.wav", struct.pack("<hh", 16384, 0) * 173)
    path = output(root, "spatial")
    be.start(160, 120)
    be.setFPS(0)
    be.camera.pos(0, 0, 0)
    be.camera.yaw(0)
    be.camera.pitch(0)
    a = be.loadModel("cube", pos=(-2, 0, 0))
    b = a.clone((2, 0, 0))
    for low, high in [(-1, 2), (2, 2), (5, 3), (0, float("inf")), (float("nan"), 3)]:
        expect(ValueError, lambda: a.playSound(sound, minDistance=low, maxDistance=high))
    expect(TypeError, lambda: be.playSound(sound, source=(0, 0)))
    expect(ValueError, lambda: be.playSound(sound, source=(0, 0, float("nan"))))
    one = a.playSound(sound, loop=True, minDistance=2, maxDistance=10)
    advance(path)  # Starts on the left, even before the first flip.
    two = be.playSound(sound, .5, True, source=b, minDistance=2, maxDistance=10)
    advance(path)
    be.stopSound(two)
    a.pos(2, 0, 0)
    be.flip()
    advance(path)
    be.camera.yaw(180)
    be.flip()
    advance(path)
    be.camera.pos(-4, 0, 0)
    be.flip()
    advance(path)
    be.camera.pos(-8, 0, 0)
    be.flip()
    advance(path)
    assert be.isSoundPlaying(one)
    be.pauseSound(one)
    be.setSoundSource(one, (-8, 1, 0), minDistance=2, maxDistance=10)
    a.unload()
    assert be.isSoundPaused(one)
    be.resumeSound(one)
    advance(path)
    be.setSoundSource(one, None)
    advance(path)
    be.setSoundSource(one, b, minDistance=2, maxDistance=10)
    be.camera.pos(0, 0, 0)
    be.setSoundVolume(one, .5)
    be.flip()
    advance(path)
    b.unload()
    assert not be.isSoundPlaying(one)
    expect(RuntimeError, be.setSoundSource, one, (1, 2, 3))
    expect(RuntimeError, lambda: b.playSound(sound))
    # A stale spatial handle must not change the next user of the same slot.
    plain = be.playSound(sound, loop=True)
    expect(RuntimeError, be.setSoundSource, one, (0, 0, 0))
    be.flip()
    advance(path)
    be.stopSound(plain)
    be.quit()
    samples = array("f", path.read_bytes())
    # Skip initial silence and short crossfades. Compare stable signal levels
    # independently of device buffer timing and the platform's file cache.
    steady = []
    for pair, group in groupby(zip(samples[::2], samples[1::2])):
        if sum(1 for _ in group) >= 1024 and (steady or pair != (0., 0.)):
            steady.append(pair)
    center = .25 / (2 ** .5)
    expected = [(.25, 0), (.25, .125), (0, .25), (.25, 0), (.125, 0),
                (0, 0), (center, center), (.5, 0), (.125, 0), (.5, 0)]
    # Control calls may straddle a callback. Require each plateau in order.
    pos = 0
    for pair in steady:
        if all(abs(x-y)<1e-6 for x,y in zip(pair,expected[pos])):
            pos += 1
            if pos == len(expected):
                break
    assert pos == len(expected), (pos, steady)
    print("SPATIAL_AUDIO_OK", pos)


def check_cursor(root):
    path = output(root, "cursor")
    sound = wav(root, "cursor.wav", struct.pack("<997h", *range(1, 998)), 1)
    play = be.playSound(sound, loop=True)
    advance(path)
    be.pauseSound(play)
    advance(path)
    be.resumeSound(play)
    advance(path)
    be.quit()
    pcm = array("f", path.read_bytes())
    assert pcm[::2] == pcm[1::2]
    sequence = [round(v * 32768) for v in pcm[::2] if v != 0]
    assert len(sequence) > 2048
    assert all(v == 1 + i % 997 for i, v in enumerate(sequence))


def check_controls(root):
    path = output(root, "controls")
    sound = wav(root, "fx.wav", struct.pack("<hh", 16384, 16384) * 480)
    for volume in [-0.1, 1.01, float("nan"), float("inf")]:
        expect(ValueError, be.playSound, sound, volume)
        expect(ValueError, be.setSoundVolume, sound, volume)
        expect(ValueError, be.setMasterVolume, volume)
    assert be.getMasterVolume() == 1
    once = be.playSound(sound)
    wait_until(lambda: not be.isSoundPlaying(once))
    assert not be.isSoundPaused(once)
    voices = [be.playSound(sound, loop=True) for _ in range(64)]
    be.stopSound(once)
    assert all(be.isSoundPlaying(v) for v in voices)
    expect(RuntimeError, be.playSound, sound)
    advance(path)
    be.stopAllSounds()
    assert not any(be.isSoundPlaying(v) for v in voices)
    be.playSound(sound, loop=True)
    sound.unload()
    sound.unload()
    assert not be.isSoundPlaying(sound)
    expect(RuntimeError, be.playSound, sound)
    be.quit()
    samples = array("f", path.read_bytes())
    assert max(samples) == 1 and samples.count(0.5) >= 960
    output(root, "restart")
    active = be.playSound(be.loadSound(str(root / "fx.wav")), loop=True)
    be.stopSound(voices[0])
    assert be.isSoundPlaying(active)
    be.quit()
    be.quit()
    assert not be.isSoundPlaying(active)
    for prefix in (b"RIFF", b"FORM", b"OggS", b"ID3", b"fLaC", b"bad"):
        (root / "bad").write_bytes(prefix + bytes(64))
        expect(RuntimeError, be.loadSound, str(root / "bad"))
    expect(RuntimeError, be.loadSound, str(root / "missing"))
    expect(ValueError, be.loadSound, "")



def check_effects(root):
    # Constant stereo fixture verifies independent saturation, original
    # volume, channel signs and resetting to the unmodified voice.
    sound = wav(root, "saturation.wav", struct.pack("<hh", 8192, -4096)*997)
    path = output(root, "distortion")
    first = be.playSound(sound,.5,True)
    advance(path)
    for value in (-.01,1.01,float("nan"),float("inf")):
        expect(ValueError,be.setSoundDistortion,first,value)
    for value in (.249,4.001,float("nan"),float("inf")):
        expect(ValueError,be.setSoundPitch,first,value)
    be.setSoundDistortion(first,1)
    advance(path)
    second=be.playSound(sound,.25,True)
    advance(path)
    be.stopSound(second)
    expect(RuntimeError,be.setSoundPitch,second,1)
    expect(RuntimeError,be.setSoundDistortion,second,0)
    be.setSoundDistortion(first)
    advance(path)
    be.quit()
    pcm=array("f",path.read_bytes())
    pairs=list(zip(pcm[::2],pcm[1::2]))
    for l,r in ((.125,-.0625),(.375,-.28125),(.4375,-.3125)):
        assert sum(abs(a-l)<1e-6 and abs(b-r)<1e-6 for a,b in pairs)>=512,(l,r)
    assert all(-1<=x<=1 for x in pcm)

    # A short periodic PCM fixture: 1/2x linearly interpolates each half
    # sample, 2x advances two samples and 1x restores the original rate.
    source=(8192,0,-8192,0)
    sound=wav(root,"pitch.wav",struct.pack("<4h",*source)*997,channels=1)
    path=output(root,"pitch")
    voice=be.playSound(sound,loop=True)
    be.pauseSound(voice)
    be.setSoundPitch(voice,.5)
    assert be.isSoundPaused(voice)
    be.resumeSound(voice)
    advance(path)
    be.setSoundPitch(voice,2)
    advance(path)
    be.setSoundPitch(voice)
    advance(path)
    be.quit()
    pcm=array("f",path.read_bytes())[::2]
    # Callback boundaries can start at any phase. Search within the captured
    # output for each exact steady sample sequence repeated at least 64 times.
    for pattern in ((.25,.125,0,-.125,-.25,-.125,0,.125),
                    (.25,-.25),(.25,0,-.25,0)):
        expected=array("f",list(pattern)*64)
        assert any(pcm[i:i+len(expected)]==expected
                   for i,x in enumerate(pcm) if x==pattern[0]),pattern
    print("AUDIO_EFFECTS_OK")

def check_codecs(root, fixtures):
    for ext in ("wav", "aiff", "flac", "mp3", "ogg"):
        path = output(root, ext)
        sound = be.loadSound(str(fixtures / ("tone." + ext)))
        assert abs(sound.duration() - 0.5) < 0.04, (ext, sound.duration())
        play = be.playSound(sound)
        wait_until(lambda: not be.isSoundPlaying(play))
        be.quit()
        left = array("f", path.read_bytes())[::2]
        assert 0.05 < max(left) < 0.2
        cycles = sum(a < 0 <= b for a, b in zip(left, left[1:]))
        assert 205 <= cycles <= 240, (ext, cycles)
        print("CODEC_OK", ext, sound.duration(), cycles)


with TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    original = Path.cwd()
    try:
        check_levels(root)
        check_cursor(root)
        check_controls(root)
        check_effects(root)
        check_spatial(root)
        if len(sys.argv) == 2:
            check_codecs(root, original / sys.argv[1])
    finally:
        be.quit()
        os.chdir(original)
print("AUDIO_OK", sys.version.split()[0])
