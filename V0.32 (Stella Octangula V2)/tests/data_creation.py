"""2D pixel cropping and local WAV output from silent caller-provided PCM."""
import os
import struct
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory


def verify(e,call=lambda f,*args,**kwargs:f(*args,**kwargs)):
    def fail(code,fn,*args,**kwargs):
        try:
            fn(*args,**kwargs)
        except Exception as error:
            assert error.tre_code==code,(repr(error),code)
        else:
            raise AssertionError(fn.__name__)

    # The 4x3 source has unique row/column colors and independent alpha.
    pixels=bytes(c for y in range(3) for x in range(4)
                 for c in (x*40,y*70,10+x+y,20+x*10+y*20))
    crop=call(e.cropImage,4,3,pixels,1,1,2,2)
    expected=pixels[20:28]+pixels[36:44]
    assert crop==(2,2,expected)
    assert e.cropImage(4,3,pixels,0,0,4,3)==(4,3,pixels)
    assert e.cropImage(4,3,pixels,3,2,1,1)==(1,1,pixels[-4:])
    fail("TRE-E002",e.cropImage,4,3,pixels,3,2,2,1)
    fail("TRE-E002",e.cropImage,4,3,pixels,-1,0,2,2)
    fail("TRE-E002",e.cropImage,4,3,pixels,0,0,0,2)
    fail("TRE-E002",e.cropImage,4,3,pixels[:-1],0,0,2,2)
    fail("TRE-E001",e.cropImage,4,3,pixels,True,0,2,2)

    with TemporaryDirectory() as directory:
        directory=Path(directory)
        # Crop output interoperates directly with the M3 image writer and loader.
        image=directory/"recorte.png"
        e.saveImage(image,*crop)
        e.start(96,64)
        try:
            tex=e.loadTexture(str(image))
            assert tex.size()==(2,2)
            new=e.createImage(*crop)
            assert new.size()==(2,2)
        finally:
            e.quit()

        # Verify RIFF metadata, little-endian byte payload, optional odd
        # padding and actual engine sound decoding (no musical test asset).
        output=directory/"silêncio.wav"
        for width in (1,2,3,4):
            for channels in (1,2):
                frames=9
                pcm=(b"\x80" if width==1 else bytes(width))*(frames*channels)
                call(e.saveWave,output,pcm,sampleRate=8000,channels=channels,sampleWidth=width)
                with wave.open(str(output),"rb") as stream:
                    assert stream.getparams()[:4]==(channels,width,8000,frames)
                    assert stream.getcomptype()=="NONE" and stream.readframes(frames)==pcm
                blob=output.read_bytes()
                assert blob[:4]==b"RIFF"
                assert struct.unpack_from("<I",blob,4)[0]==len(blob)-8
                assert struct.unpack_from("<I",blob,40)[0]==len(pcm)
                assert len(blob)==44+len(pcm)+(len(pcm)&1)
                sound=e.loadSound(str(output))
                assert abs(sound.duration()-frames/8000)<1e-6
                sound.unload()
        old=output.read_bytes()
        fail("TRE-E002",e.saveWave,output,b"",sampleWidth=1)
        fail("TRE-E002",e.saveWave,output,b"\0",sampleWidth=2)
        fail("TRE-E002",e.saveWave,output,bytes(8),channels=3)
        fail("TRE-E002",e.saveWave,output,bytes(8),sampleWidth=5)
        fail("TRE-E002",e.saveWave,output,bytes(8),sampleRate=999)
        fail("TRE-E001",e.saveWave,output,[0,0])
        fail("TRE-E002",e.saveWave,directory/"bad.mp3",bytes(8))
        fail("TRE-E011",e.saveWave,directory/"missing"/"out.wav",bytes(8))
        assert output.read_bytes()==old
        assert not list(directory.glob(".tre-wave-*"))


if __name__=="__main__":
    os.environ.setdefault("SDL_AUDIODRIVER","dummy")
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/"Compilations"))
    import tre
    verify(tre)
    print("DATA_CREATION_OK",sys.version.split()[0])
