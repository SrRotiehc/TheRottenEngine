"""Join explicit local sources using only synthetic color and silent PCM."""
from pathlib import Path
import json
import subprocess
import tempfile
import sys
from unittest.mock import patch

def fail(kind,f,*args,**kwargs):
    try:f(*args,**kwargs)
    except kind as exc:
        assert getattr(exc,"tre_code",None),exc
    else:raise AssertionError(f)

def probe(path,expected):
    data=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],
                        stdout=subprocess.PIPE,check=True,timeout=15)
    info=json.loads(data.stdout)
    assert len(info["streams"])==2
    video=next(s for s in info["streams"] if s["codec_type"]=="video")
    audio=next(s for s in info["streams"] if s["codec_type"]=="audio")
    assert (video["width"],video["height"])==(64,48)
    assert int(audio["sample_rate"])==48000
    assert abs(float(info["format"]["duration"])-expected)<.2,info["format"]
    # Decode fixture to verify the intended tracks are actually present.
    frame=subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:v:0",
                          "-frames:v","1","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],
                         stdout=subprocess.PIPE,check=True,timeout=15).stdout
    assert len(frame)==64*48*3 and frame[0]>220 and frame[1]<25 and frame[2]<25
    pcm=subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(path),"-map","0:a:0",
                        "-f","s16le","-ac","1","-ar","48000","pipe:1"],
                       stdout=subprocess.PIPE,check=True,timeout=15).stdout
    assert abs(len(pcm)/(48000*2)-expected)<.2 and not any(pcm)

def verify(e,call):
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        video=root/"red source.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi",
                        "-i","color=c=red:s=64x48:r=20:d=2","-c:v","mpeg4",
                        "-threads","1","-pix_fmt","yuv420p",str(video)],
                       check=True,timeout=30)
        short=root/"silent short.wav"
        long=root/"silent long.wav"
        call(e.saveWave,short,bytes(8000),sampleRate=8000,channels=1,sampleWidth=2)
        call(e.saveWave,long,bytes(48000),sampleRate=8000,channels=1,sampleWidth=2)
        original_video=video.read_bytes()
        original_audio=short.read_bytes()
        target=root/"joined.mp4"
        assert Path(call(e.muxMedia,video,short,target))==target
        probe(target,2)
        original_target=target.read_bytes()
        cut=root/"cut.mp4"
        call(e.muxMedia,video,short,cut,fit="shortest")
        probe(cut,.5)
        trimmed=root/"trimmed.mp4"
        call(e.muxMedia,video,long,trimmed)
        probe(trimmed,2)
        assert video.read_bytes()==original_video and short.read_bytes()==original_audio

        fail(FileExistsError,e.muxMedia,video,short,target)
        fail(ValueError,e.muxMedia,video,short,video,overwrite=True)
        fail(ValueError,e.muxMedia,video,short,short,overwrite=True)
        fail(ValueError,e.muxMedia,"https://example.invalid/movie.mp4",short,target)
        fail(ValueError,e.muxMedia,video,"https://example.invalid/audio.wav",target)
        fail(ValueError,e.muxMedia,video,short,target,fit="unknown",overwrite=True)
        fail(ValueError,e.muxMedia,video,video,target,overwrite=True)
        fail(ValueError,e.muxMedia,short,video,target,overwrite=True)
        malformed=root/"bad.wav"
        malformed.write_text("not audio")
        fail(RuntimeError,e.muxMedia,video,malformed,target,overwrite=True)
        assert target.read_bytes()==original_target

        # Failure in the actual conversion (after source probes) must clean
        # its temporary sibling and preserve an existing destination.
        run=e._media_command
        def process(args,*a,**kw):
            if Path(args[0]).stem.lower()=="ffmpeg":
                raise e._tre_error(TimeoutError("TRE media command timed out"),"TRE-E011")
            return run(args,*a,**kw)
        with patch.object(e,"_media_command",side_effect=process):
            fail(TimeoutError,e.muxMedia,video,short,target,overwrite=True,timeout=1)
        assert target.read_bytes()==original_target
        assert not list(root.glob(".tre-mux-*"))
        call(e.muxMedia,video,short,target,fit="shortest",overwrite=True)
        probe(target,.5)

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
    import tre
    verify(tre,lambda f,*a,**kw:f(*a,**kw))
    print("MEDIA_MUX_OK")
