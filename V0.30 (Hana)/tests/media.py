"""Decode actual RGBA, opaque and animated files and verify both GL paths."""
from pathlib import Path
import ctypes
import math
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib
os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be
gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")

def png(path,rgba):
    def chunk(tag,data):
        return struct.pack(">I",len(data))+tag+data+struct.pack(">I",zlib.crc32(tag+data))
    header=struct.pack(">IIBBBBB",32,32,8,6,0,0,0)
    data=zlib.compress((b"\0"+bytes(rgba)*32)*32)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",header)+chunk(b"IDAT",data)+chunk(b"IEND",b""))

def pixel(draw):
    draw.render()
    be.renderScene()
    rgba=(ctypes.c_ubyte*4)()
    gl.glReadPixels(48,48,1,1,0x1908,0x1401,rgba)
    assert gl.glGetError()==0
    be.flip()
    return tuple(rgba[:3])

def check(source):
    hud=be.loadHud(source,pos=(0,0),size=(96,96))
    model=be.loadModel(texture=source,lit=False)
    for draw in (hud,model):
        v=pixel(draw)
        assert 115<v[0]<140 and v[1]<8 and v[2]<8,v
    hud.renderInstances([(0,0),(50,0)], sizes=[(40,40)]*2)
    be.flip()
    assert be.renderStats()["hudItems"]==2
    source.seek(.6)
    for draw in (hud,model):
        v=pixel(draw)
        assert v[1]>245 and v[0]<8,v
    source.stop()
    assert source.time()==0 and not source.playing()
    source.volume(.25)
    source.play(loop=True)
    assert source.looping() and source.playing() and source.volume()==.25
    for i in range(100):
        time.sleep(.01)
        be.flip()
        if source.time()>.03: break
    assert source.time()>.03,source.time()
    source.pause()
    t=source.time()
    time.sleep(.03)
    be.flip()
    assert source.paused() and source.time()==t
    source.seek(.65)
    assert source.paused() and abs(source.time()-.65)<1e-6
    source.resume()
    assert source.playing()
    source.volume(0)
    assert pixel(hud)[1]>245
    source.stop()
    source.unload()

with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)/"mídia local"
    root.mkdir()
    paths=[root/"0.png",root/"1.png"]
    png(paths[0],(255,0,0,128))
    png(paths[1],(0,255,0,255))
    mov=root/"alpha.mov"
    mp4=root/"opaque.mp4"
    gif=root/"sample.gif"
    apng=root/"sprite.apng"
    tone=root/"sound.wav"
    cmd=["ffmpeg","-v","error","-nostdin","-filter_threads","1"]
    subprocess.run(cmd+["-f","lavfi","-i","sine=frequency=440:duration=1",str(tone)],check=True)
    stream=cmd+["-framerate","2","-start_number","0","-i",str(root/"%d.png")]
    subprocess.run(stream+["-i",str(tone),"-c:v","qtrle","-pix_fmt","argb","-c:a","pcm_s16le",str(mov)],check=True)
    subprocess.run(stream+["-c:v","mpeg4","-pix_fmt","yuv420p",str(mp4)],check=True)
    subprocess.run(stream+[str(gif)],check=True)
    subprocess.run(stream+["-f","apng","-plays","1",str(apng)],check=True)
    be.start(96,96)
    be.setFPS(0)
    be.windowColor((0,0,0))
    sequence=be.loadAnimation([str(p) for p in paths],fps=2,sound=str(tone))
    assert sequence.hasAudio()
    check(sequence)
    video=be.loadVideo(str(mov))
    assert video.hasAudio() and video.size()==(32,32) and video.duration()==1
    check(video)
    opaque=be.loadVideo(str(mov),alpha=False,audio=False)
    assert not opaque.hasAudio() and pixel(be.loadHud(opaque,size=(96,96)))==(255,0,0)
    opaque.unload()
    for file in [mp4,gif,apng]:
        video=be.loadVideo(str(file))
        assert not video.hasAudio()
        red=pixel(be.loadModel("plane",texture=video,lit=False))[0]
        assert 115<red<140 if file==apng else red>200, (file,red)
        video.play()
        video.seek(.7)
        assert pixel(be.loadHud(video,size=(96,96)))[1]>200
        video.unload()
    # A failed seek must never resume playback with a missing decoder.
    broken=root/"retry.mov"
    broken.write_bytes(mov.read_bytes())
    retry=be.loadVideo(str(broken),audio=False)
    retry.seek(retry.duration())
    broken.unlink()
    for attempt in (lambda: retry.seek(.6), retry.play):
        try:
            attempt()
        except RuntimeError as error:
            assert "TRE" in str(error) and "FFmpeg" in str(error),error
        else:
            raise AssertionError("missing video unexpectedly reopened")
        assert not retry.playing() and not retry.paused()
        be.flip()
    broken.write_bytes(mov.read_bytes())
    retry.play()
    assert retry.playing() and pixel(be.loadHud(retry,size=(96,96)))[1]>245
    retry.unload()
    animated=be.loadAnimation(str(apng),sound=str(tone))
    assert animated.hasAudio()
    animated.play()
    be.quit()
    assert not animated.playing()
    print("MEDIA_OK",sys.version.split()[0])
