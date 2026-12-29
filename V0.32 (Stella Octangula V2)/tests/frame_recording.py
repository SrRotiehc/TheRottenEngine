"""Fixed-FPS recording of TRE's active render view, with no desktop/audio."""
from pathlib import Path
import json
import subprocess
import tempfile
from unittest.mock import patch
import sys

def fail(kind, function, *args, **kwargs):
    try:
        function(*args,**kwargs)
    except kind as error:
        assert getattr(error,"tre_code",None),error
    else:
        raise AssertionError(function)

def _check_video(path,width,height,count,fps):
    probe=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],
                         check=True,stdout=subprocess.PIPE,timeout=15)
    result=json.loads(probe.stdout)
    assert len(result["streams"])==1
    stream=result["streams"][0]
    assert stream["codec_type"]=="video" and stream["width"]==width and stream["height"]==height
    assert abs(float(result["format"]["duration"])-count/fps)<.051
    raw=subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(path),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                       check=True,stdout=subprocess.PIPE,timeout=15).stdout
    assert len(raw)==width*height*3*count
    return raw

def _verify(e,call,draw,folder):
    path=folder/"frame.mp4"
    rec=call(e.recordVideo,path,10,maxFrames=2)
    assert call(rec.frameCount)==0
    fail(RuntimeError,rec.finish)
    draw((255,0,0))
    assert call(rec.append)==1
    draw((0,0,255))
    assert call(rec.append)==2
    fail(ValueError,rec.append)
    assert Path(call(rec.finish))==path
    assert call(rec.frameCount)==2
    fail(RuntimeError,rec.append)
    raw=_check_video(path,64,32,2,10)
    assert raw[0]>220 and raw[1]<25 and raw[2]<25,raw[:3]
    at=64*32*3
    assert raw[at]<25 and raw[at+1]<25 and raw[at+2]>220,raw[at:at+3]
    initial=path.read_bytes()

    fail(FileExistsError,e.recordVideo,path)
    too_small=e.recordVideo(folder/"too_small.mp4",10,maxBytes=1)
    draw((0,255,0))
    fail(ValueError,too_small.append)
    assert too_small.frameCount()==0
    call(too_small.cancel)
    assert not (folder/"too_small.mp4").exists()
    call(too_small.cancel)

    # Encoder timeout leaves existing output untouched and permits retry.
    retry=e.recordVideo(path,10,overwrite=True,timeout=2)
    draw((255,0,0))
    retry.append()
    run=e._media_command
    def process(args,*a,**kw):
        if Path(args[0]).stem.lower()=="ffmpeg":
            raise e._tre_error(TimeoutError("TRE media command timed out"),"TRE-E011")
        return run(args,*a,**kw)
    with patch.object(e,"_media_command",side_effect=process):
        fail(TimeoutError,retry.finish)
    assert path.read_bytes()==initial and retry.frameCount()==1
    assert not list(folder.glob(".tre-record-*"))
    retry.cancel()
    assert path.read_bytes()==initial

    with e.recordVideo(folder/"cancelled.mp4",10,maxSeconds=.1) as cancelled:
        draw((0,255,0))
        cancelled.append()
        fail(ValueError,cancelled.append)
    assert not (folder/"cancelled.mp4").exists()
    fail(ValueError,e.recordVideo,folder/"record.avi")
    fail(ValueError,e.recordVideo,"https://example.invalid/record.mp4")
    fail(ValueError,e.recordVideo,folder/"record.mp4",fps=0)

def verify(e,call):
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        e.start(96,64)
        e.setResolution(64,32)
        e.setFPS(0)
        try:
            def draw(color):
                e.flip()
                e.windowColor(color)
            _verify(e,call,draw,folder)
            changed=e.recordVideo(folder/"changed.mp4",10)
            draw((255,0,0))
            changed.append()
            e.flip()
            e.setResolution(32,16)
            fail(ValueError,changed.append)
            changed.cancel()

            # Record a secondary TRE camera target inside its draw callback.
            target=e.createRenderTarget(32,16)
            offscreen=e.recordVideo(folder/"target.mp4",10)
            def capture(color):
                def scene():
                    e.loadHud("square",pos=(0,0),size=(32,16),color=color,transparent=False).render()
                    offscreen.append()
                target.capture(scene)
            capture((0,255,0))
            capture((0,0,255))
            offscreen.finish()
            raw=_check_video(folder/"target.mp4",32,16,2,10)
            assert raw[0]<25 and raw[1]>220 and raw[2]<25,raw[:3]
            at=32*16*3
            assert raw[at]<25 and raw[at+1]<25 and raw[at+2]>220,raw[at:at+3]
        finally:
            e.quit()

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("FRAME_RECORDING_OK")
