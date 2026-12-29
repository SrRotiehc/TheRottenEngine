"""SDL dummy capture only: never opens a real microphone in this test."""
import os
from pathlib import Path
import sys
import tempfile
import time
import wave

def fail(kind, f, *args, **kwargs):
    try:f(*args,**kwargs)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def until(predicate,timeout=3):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if predicate():return
        time.sleep(.01)
    assert predicate(),"SDL dummy input did not provide data"

def verify(e,call):
    # The API audit sets this before importing tre. Do not silently fall back
    # to a physical microphone if the test runner is misconfigured.
    assert os.environ.get("SDL_AUDIODRIVER")=="dummy"
    names=call(e.audioInputDevices)
    assert isinstance(names,list) and all(isinstance(n,str) for n in names)
    device=names[0] if names else None
    capture=call(e.openAudioInput,device,sampleRate=8000,channels=1,sampleWidth=2,bufferSeconds=.05)
    try:
        assert call(capture.format)==(8000,1,2)
        assert not call(capture.running)
        assert call(capture.available)==0
        assert call(capture.read)==b""
        time.sleep(.10)
        assert capture.available()==0 # opening a paused input never captures
        call(capture.start)
        assert call(capture.running)
        until(lambda:capture.dropped()>0)
        call(capture.stop)
        assert not capture.running()
        assert capture.available()==400 and call(capture.dropped)>0
        count=capture.available()
        prefix=call(capture.read,10)
        assert len(prefix)==20 and capture.available()==count-10
        pcm=prefix+capture.read()
        assert len(pcm)==800 and not any(pcm)
        assert capture.available()==0
        fail(ValueError,capture.read,-1)
        call(capture.clear)
        assert capture.dropped()==0
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"dummy_mic.wav"
            call(e.saveWave,path,pcm,sampleRate=8000,channels=1,sampleWidth=2)
            with wave.open(str(path),"rb") as w:
                assert (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())==(8000,1,2,400)
                assert w.readframes(400)==pcm
            # Capture and playback own distinct SDL audio subsystem references.
            capture.start()
            sound=e.loadSound(str(path))
            playback=e.playSound(sound)
            until(lambda:capture.available()>0)
            capture.stop()
            call(capture.close)
            assert not capture.running()
            sound.unload()
        fail(RuntimeError,capture.start)
        fail(RuntimeError,capture.read)
        call(capture.close)
    finally:
        capture.close()

    for width in (1,4):
        other=e.openAudioInput(sampleRate=16000,channels=2,sampleWidth=width,bufferSeconds=.1)
        try:
            assert other.format()==(16000,2,width)
            other.start(clear=False)
            until(lambda:other.available()>0)
            other.stop()
            samples=other.read()
            assert len(samples)>0 and len(samples)%(2*width)==0
        finally:
            other.close()

    fail(ValueError,e.openAudioInput,sampleRate=0)
    fail(ValueError,e.openAudioInput,channels=3)
    fail(ValueError,e.openAudioInput,sampleWidth=3)
    fail(ValueError,e.openAudioInput,bufferSeconds=31)
    surviving=e.openAudioInput(sampleRate=8000,bufferSeconds=.1)
    surviving.start()
    until(lambda:surviving.available()>0)
    e.quit()
    assert not surviving.running()
    fail(RuntimeError,surviving.read)
    surviving.close()
    # A fresh input works after the global quit closed both audio subsystems.
    reopened=e.openAudioInput(sampleRate=8000,bufferSeconds=.1)
    reopened.close()
    e.quit()

if __name__=="__main__":
    os.environ["SDL_AUDIODRIVER"]="dummy"
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("AUDIO_INPUT_OK")
