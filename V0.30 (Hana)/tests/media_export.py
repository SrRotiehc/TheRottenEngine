"""Test offline local-only media editing with silence and color frames."""
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import shutil
from unittest.mock import patch
import wave

def verify(e, call):
    # Isolated standalone CI does not add the script directory to sys.path.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from media_process import verify as verify_media_process
    verify_media_process(e)
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        source=folder/"sílence input.wav"
        with wave.open(str(source),"wb") as w:
            w.setparams((1,2,48000,0,"NONE","not compressed"))
            w.writeframes(bytes(48000*2*2))
        original=source.read_bytes()
        result=folder/"silence edit.wav"
        assert Path(call(e.exportMedia,source,result,start=.25,end=1.25,pitch=1.5,volume=.5))==result
        with wave.open(str(result),"rb") as w:
            assert abs(w.getnframes()/w.getframerate()-1)<.1
            assert set(w.readframes(w.getnframes()))=={0}
        assert source.read_bytes()==original
        existing=result.read_bytes()
        def rejects(kind,*args,**opts):
            try:e.exportMedia(*args,**opts)
            except kind as exc:
                assert getattr(exc,"tre_code",None), exc
            else:raise AssertionError((args,opts))
        rejects(FileExistsError,source,result)
        rejects(ValueError,source,source,overwrite=True)
        rejects(ValueError,"https://example.invalid/movie.mp4",result)
        rejects(ValueError,source,folder/"out.wav",start=2)
        rejects(ValueError,source,folder/"out.wav",pitch=math.nan)
        rejects(ValueError,source,folder/"out.wav",end=.5,start=.75)
        assert result.read_bytes()==existing

        video=folder/"color.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi",
                        "-i","color=c=red:s=64x48:r=20:d=2","-c:v","mpeg4",
                        "-threads","1","-pix_fmt","yuv420p",str(video)],check=True,timeout=30)
        target=folder/"video_edit.mp4"
        call(e.exportMedia,video,target,start=.25,end=1.25,crop=(4,4,40,32),size=(32,24))
        probe=subprocess.run(["ffprobe","-v","error","-of","json","-show_streams","-show_format",str(target)],
                            stdout=subprocess.PIPE,check=True,timeout=15)
        info=json.loads(probe.stdout)
        assert info["streams"][0]["width"]==32 and info["streams"][0]["height"]==24
        assert abs(float(info["format"]["duration"])-1)<.1
        before=target.read_bytes()
        rejects(ValueError,video,target,crop=(0,0,100,100),overwrite=True)
        assert target.read_bytes()==before
        rejects(ValueError,video,folder/"audio.wav")
        rejects(ValueError,video,folder/"video2.mp4",pitch=2)
        bad=folder/"bad.wav"
        bad.write_text("not media")
        rejects(RuntimeError,bad,target,overwrite=True)
        assert target.read_bytes()==before
        # FFmpeg absent/timeout after a successful probe must retain old output
        # and clean the sibling temporary file.
        which=shutil.which
        with patch.object(shutil,"which",side_effect=lambda name: None if name=="ffmpeg" else which(name)):
            rejects(RuntimeError,source,result,overwrite=True)
        run=e._media_command
        def process(args,*a,**kw):
            if Path(args[0]).stem.lower()=="ffmpeg":
                raise e._tre_error(TimeoutError("TRE media command timed out"),"TRE-E011")
            return run(args,*a,**kw)
        with patch.object(e,"_media_command",side_effect=process):
            rejects(TimeoutError,source,result,overwrite=True,timeout=1)
        assert result.read_bytes()==existing
        assert not list(folder.glob(".tre-media-*"))
        call(e.exportMedia,source,result,start=0,end=.5,overwrite=True)
        with wave.open(str(result),"rb") as w:
            assert abs(w.getnframes()/w.getframerate()-.5)<.01

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre as e
    verify(e,lambda f,*a,**kw:f(*a,**kw))
    print("MEDIA_EXPORT_OK")
