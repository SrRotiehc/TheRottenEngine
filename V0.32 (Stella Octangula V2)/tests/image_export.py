"""Round-trip raw RGBA and actual TRE frame exports, without Pillow."""
import struct
import sys
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory


def png_pixels(path):
    blob=path.read_bytes()
    assert blob[:8]==b"\x89PNG\r\n\x1a\n"
    pos=8
    compressed=[]
    while pos<len(blob):
        count,kind=struct.unpack_from(">I4s",blob,pos)
        data=blob[pos+8:pos+8+count]
        assert struct.unpack_from(">I",blob,pos+8+count)[0]==zlib.crc32(data,zlib.crc32(kind))
        pos+=count+12
        if kind==b"IHDR":
            w,h,depth,color,compression,filtration,interlace=struct.unpack(">IIBBBBB",data)
            assert (depth,color,compression,filtration,interlace)==(8,6,0,0,0)
        elif kind==b"IDAT":
            compressed.append(data)
        elif kind==b"IEND":
            break
    raw=zlib.decompress(b"".join(compressed))
    stride=w*4+1
    assert len(raw)==stride*h and all(raw[y*stride]==0 for y in range(h))
    return w,h,b"".join(raw[y*stride+1:(y+1)*stride] for y in range(h))


def pixel(frame,x,y):
    w,h,rgba=frame
    offset=(y*w+x)*4
    return tuple(rgba[offset:offset+4])


def close_color(actual, expected, tolerance=3):
    assert all(abs(a-b)<=tolerance for a,b in zip(actual,expected)), (actual,expected)


def fail(kind,fn,*args,**kwargs):
    try:
        fn(*args,**kwargs)
    except kind:
        return
    raise AssertionError(fn.__name__)


def verify(e,call=lambda f,*args,**kw:f(*args,**kw)):
    rgba=bytes((255,0,0,255, 0,255,0,255,
                0,0,255,255, 255,255,0,0))
    with TemporaryDirectory() as folder:
        folder=Path(folder)
        png=folder/"rgba.png"
        call(e.saveImage,png,2,2,rgba)
        assert png_pixels(png)==(2,2,rgba)
        original=png.read_bytes()
        fail(ValueError,e.saveImage,png,2,2,rgba+b"0")
        fail(ValueError,e.saveImage,png,0,2,b"")
        fail(ValueError,e.saveImage,png,99999,99999,b"")
        fail(TypeError,e.saveImage,png,2,2,list(rgba))
        assert png.read_bytes()==original
        fail(ValueError,e.saveImage,folder/"unsupported.bmp",2,2,rgba)
        fail(ValueError,e.saveImage,png,2,2,rgba,quality=0)
        assert not list(folder.glob(".tre-image-*"))

        # JPEG encode does not need a graphics context; alpha is discarded.
        # Test broad solid color, so expected lossy differences are small.
        jpeg=folder/"solid.jpg"
        solid=bytes((210,30,80,127))*16*16
        e.saveImage(jpeg,16,16,solid,quality=100)
        assert jpeg.read_bytes()[:2]==b"\xff\xd8"

        e.start(128,96)
        texture=None
        try:
            e.setFPS(0)
            e.setResolution(64,32)
            e.windowColor((0,0,0))
            texture=call(e.createImage,2,2,rgba)
            assert texture.size()==(2,2)
            fail(ValueError,e.createImage,2,2,b"\0")
            e.loadHud(texture,pos=(0,0),size=(64,32),smooth=False).render()
            frame=call(e.captureFrame)
            assert frame[:2]==(64,32)
            close_color(pixel(frame,10,5),(255,0,0,255))
            close_color(pixel(frame,50,5),(0,255,0,255))
            close_color(pixel(frame,10,25),(0,0,255,255))
            close_color(pixel(frame,50,25),(0,0,0,255))
            screen=folder/"screen.png"
            call(e.screenshot,screen)
            assert png_pixels(screen)==frame
            e.flip()

            e.loadHud(e.loadTexture(str(png)),pos=(0,0),size=(64,32),smooth=False).render()
            assert e.captureFrame()==frame
            e.flip()

            e.loadHud(e.loadTexture(str(jpeg)),pos=(0,0),size=(64,32),smooth=False).render()
            close_color(pixel(e.captureFrame(),32,16),(210,30,80,255),5)
            e.flip()

            # Camera effects and HUD/layers should affect the captured view
            # before presenting it. A new blank frame starts with its background.
            e.windowColor((255,0,0))
            e.camera.filter("invert")
            e.camera.includeHud(True)
            e.loadHud("square",pos=(0,0),size=(32,32),color=(0,255,0)).render()
            overlay=e.loadHud("square",pos=(0,0),size=(8,8),color=(255,255,0))
            overlay.layer("overlay")
            overlay.render()
            filtered=e.captureFrame()
            close_color(pixel(filtered,4,4),(255,255,0,255),5)
            close_color(pixel(filtered,16,16),(255,0,255,255),5)
            close_color(pixel(filtered,48,16),(0,255,255,255),5)
            e.flip()
            e.camera.resetEffects()
            e.windowColor((5,10,20))
            blank=e.captureFrame()
            close_color(pixel(blank,32,16),(5,10,20,255))

            # A normal drawable (no setResolution FBO) must also be readable,
            # including after compositing camera effects.
            e.flip()
            e.setResolution()
            e.windowColor((32,64,96))
            e.camera.filter("invert")
            direct=e.captureFrame()
            assert direct[:2]==e.resolution()
            close_color(pixel(direct,10,5),(223,191,159,255),5)
            e.flip()
            e.camera.resetEffects()
            e.windowColor((16,32,64))
            direct=e.captureFrame()
            close_color(pixel(direct,10,5),(16,32,64,255))
            texture.unload()
            fail(RuntimeError,texture.size)
            texture=e.createImage(2,2,rgba)
        finally:
            e.quit()
        fail(RuntimeError,texture.size)
        fail(RuntimeError,e.captureFrame)


if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/"Compilations"))
    import tre
    verify(tre)
    print("IMAGE_EXPORT_OK",sys.version.split()[0])
