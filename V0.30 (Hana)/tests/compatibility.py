"""Real window check. Works with native Windows drivers, X11 and Wayland."""
from pathlib import Path
import argparse
import os
import sys
import tempfile
import wave

ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--engine",type=Path,default=ROOT/"Compilations")
    p.add_argument("--driver")
    p.add_argument("--mesa",type=Path)
    p.add_argument("--no-audio",action="store_true")
    args=p.parse_args()
    if args.driver:os.environ["SDL_VIDEODRIVER"]=args.driver
    if args.no_audio:os.environ["SDL_AUDIODRIVER"]="tre_no_such_driver"
    sys.path.insert(0,str(args.engine.resolve()))
    import tre as b
    assert Path(b.__file__).resolve().parent in (args.engine.resolve(),args.engine.resolve()/"tre")
    print(sys.version.split()[0],b.__file__,flush=True)
    for mode in ("auto","legacy","modern","mobile"):
        b.setCompatibility(mode)
        if args.mesa:b.setGPU("mesa",path=str(args.mesa.resolve()))
        b.start(240,160,"TRE · ação 雪")
        try:
            b.setFPS(0)
            caps=b.capabilities()
            print(mode,caps["effective"],caps["videoDriver"],b.gpuName(),b._versions()["sdl_linked"],flush=True)
            if args.driver:assert caps["videoDriver"]==args.driver
            if mode=="legacy":assert not caps["gpuSkinning"] and caps["shadowSize"]<=1024
            if mode=="mobile":assert caps["shadowSize"]<=512
            assert b.safeArea()==(0,0,*b.resolution())
            b.camera.pos(0,0,0)
            obj=b.loadModel("cube",pos=(0,0,-3),color=(255,0,0),lit=False)
            b.windowColor((0,0,0))
            obj.render()
            w,h,pixels=b.captureFrame()
            assert pixels[((h//2)*w+w//2)*4]>200
            b.flip()
            # Four samples cannot use the single-sample GL backend.
            ref=b.raytraceImage([obj],24,24,samples=4)
            assert b.raytraceImage([obj],24,24,samples=4,backend="gpu")==ref
            assert b.createTexture(4,4,bytes(8),"bc1").textureFormat() in ("bc1","rgba8")
            if args.no_audio:
                with tempfile.TemporaryDirectory() as d:
                    wav=Path(d)/"som.wav"
                    with wave.open(str(wav),"wb") as stream:
                        stream.setparams((1,2,48000,0,"NONE","NONE"))
                        stream.writeframes(bytes(2048))
                    clip=b.loadSound(str(wav))
                    for _ in range(72):
                        assert not b.isSoundPlaying(b.playSound(clip))
                    assert b.capabilities()["silentOutput"]
        finally:b.quit()
    b.setCompatibility(None)
    print("TRE_COMPATIBILITY_OK")
if __name__=="__main__":main()
