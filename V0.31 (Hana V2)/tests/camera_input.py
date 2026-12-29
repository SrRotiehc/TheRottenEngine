"""Only synthetic video fixtures; no physical camera is accessed."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

def until(test,timeout=4):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        if test():return
        time.sleep(.01)
    assert test(),"camera input test timed out"

def fail(kind,f,*args,**kwargs):
    try:f(*args,**kwargs)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def synthetic(device,size,fps,seconds):
    w,h=size
    # Only the internal test harness can replace the real device command.
    # No public path permits lavfi, URLs or arbitrary executable arguments.
    return ["ffmpeg","-nostdin","-v","error","-xerror","-re","-f","lavfi","-filter_threads","1",
            "-i",f"color=c=red:s={w}x{h}:r={fps}","-an","-threads:v","1",
            "-pix_fmt","rgba","-c:v","rawvideo","-f","rawvideo","pipe:1"]

def verify(e,call):
    device="/dev/video0" if sys.platform.startswith("linux") else "TRE synthetic camera"
    fail(ValueError,e.openCameraInput,"https://example.invalid/live.mp4")
    fail(ValueError,e.openCameraInput,device,(4096,2160))
    fail(ValueError,e.openCameraInput,device,fps=0)
    fail(ValueError,e.openCameraInput,device,maxSeconds=301)
    with patch.object(e,"_camera_command",side_effect=synthetic):
        cap=call(e.openCameraInput,device,(64,48),10,maxSeconds=10,frameTimeout=3)
        assert not call(cap.running)
        assert call(cap.read) is None
        assert call(cap.format)==(64,48,10)
        assert call(cap.received)==0 and call(cap.dropped)==0
        assert call(cap.error) is None
        assert cap._session is None
        try:
            call(cap.start)
            until(lambda:cap.received()>=3)
            assert cap.running() and cap.dropped()>=2
            fail(RuntimeError,cap.start)
            frame=call(cap.read)
            assert frame[:2]==(64,48)
            assert len(frame[2])==64*48*4
            first=frame[2][:4]
            assert first[0]>220 and first[1]<20 and first[2]<20 and first[3]==255
            until(lambda:cap.received()>=4)
            call(cap.stop)
            assert not cap.running()
            assert cap._session.process.poll() is not None
            assert all(not t.is_alive() for t in cap._session.threads)
            assert cap.error() is None
            frame=cap.read()
            if frame is not None:
                assert frame[:2]==(64,48)
            assert cap.read() is None
            cap.start()
            until(lambda:cap.received()>0)
        finally:
            call(cap.close)
        assert not cap.running()
        fail(RuntimeError,cap.read)
        call(cap.close)

        # A wall duration limit stops a never-ending fixture automatically.
        limited=e.openCameraInput(device,(64,48),10,maxSeconds=1,frameTimeout=3)
        limited.start()
        until(lambda:not limited.running())
        assert limited.received()>0
        limited.close()
        # Global TRE quit must close configured and active capture handles.
        survivor=e.openCameraInput(device,(64,48),10,maxSeconds=10,frameTimeout=3)
        survivor.start()
        until(lambda:survivor.received()>0)
        e.quit()
        assert not survivor.running()
        fail(RuntimeError,survivor.start)

    # A stalled child is a private process test fixture, not a camera source.
    stalled_args=[sys.executable,"-c","import time; time.sleep(30)"]
    with patch.object(e,"_camera_command",return_value=stalled_args):
        stalled=e.openCameraInput(device,(64,48),10,maxSeconds=5,frameTimeout=.25)
        stalled.start()
        until(lambda:stalled.error() is not None)
        until(lambda:not stalled.running())
        fail(RuntimeError,stalled.read)
        assert "timeout" in stalled.error()
        stalled.close()

    if sys.platform=="win32":
        # A package-manager shim can launch the real executable, then exit or
        # block. The descendant inherits a pipe, so terminating the shim alone
        # does not unblock the reader. Use only a synthetic owned process tree.
        child=("import sys,time; "
               "sys.stdout.buffer.write(bytes((255,0,0,255))*64*48); "
               "sys.stdout.buffer.flush(); time.sleep(30)")
        launcher=("import subprocess,sys; "
                  "subprocess.Popen([sys.executable,'-c',"+repr(child)+"], "
                  "stdin=subprocess.DEVNULL,stdout=sys.stdout,stderr=sys.stderr)")
        shim=[sys.executable,"-c",launcher]
        with patch.object(e,"_camera_command",return_value=shim):
            owned=e.openCameraInput(device,(64,48),10,maxSeconds=10,frameTimeout=3)
            owned.start()
            session=owned._session
            until(lambda:owned.received()>0)
            until(lambda:session.process.poll() is not None)
            assert owned.running() # child is still in the owned job
            owned.stop()
            assert all(not t.is_alive() for t in session.threads)
            assert session._job is None
            assert owned.read()[:2]==(64,48)
            owned.close()
            # Watchdog must close the same tree, even after its root exits.
            watchdog=e.openCameraInput(device,(64,48),10,maxSeconds=8,frameTimeout=2)
            watchdog.start()
            session=watchdog._session
            until(lambda:watchdog.received()>0)
            until(lambda:session.process.poll() is not None)
            until(lambda:watchdog.error() is not None)
            until(lambda:not watchdog.running())
            assert watchdog.read()[:2]==(64,48)
            fail(RuntimeError,watchdog.read)
            watchdog.close()
            assert all(not t.is_alive() for t in session.threads)
            assert session._job is None

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("CAMERA_INPUT_OK")
