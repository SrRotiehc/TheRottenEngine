"""Explicit texture storage must produce correctly sampled real pixels."""
import struct
import sys
from pathlib import Path


def verify(e,call=lambda f,*args,**kwargs:f(*args,**kwargs)):
    def fail(kind,fn,*args,**kwargs):
        try:
            fn(*args,**kwargs)
        except kind as error:
            assert error.tre_code in ("TRE-E001","TRE-E002","TRE-E003")
            return
        raise AssertionError(fn.__name__)

    e.start(96,64)
    textures=[]
    try:
        e.setFPS(0)
        e.windowColor((0,0,0))
        supported=call(e.textureFormats)
        assert set(("r8","rg8","rgb8","rgba8","rgba16","rgba16f","rgba32f")) <= set(supported)

        def visible(texture,expected):
            e.loadHud(texture,pos=(0,0),size=(96,64),smooth=False).render()
            w,h,rgba=e.captureFrame()
            offset=((h//2)*w+w//2)*4
            result=tuple(rgba[offset:offset+4])
            assert all(abs(a-b)<=2 for a,b in zip(result,expected)), (result,expected)
            e.flip()

        for name,data,expected in (
            ("r8",bytes((64,)),(64,0,0,255)),
            ("rg8",bytes((64,128)),(64,128,0,255)),
            ("rgb8",bytes((64,128,192)),(64,128,192,255)),
            ("rgba8",bytes((64,128,192,255)),(64,128,192,255)),
            ("rgba16",struct.pack("<4H",16384,32768,49152,65535),(64,128,191,255)),
            ("rgba16f",struct.pack("<4e",.25,.5,.75,1),(64,128,191,255)),
            ("rgba32f",struct.pack("<4f",.25,.5,.75,1),(64,128,191,255)),
        ):
            texture=call(e.createTexture,1,1,data,name)
            textures.append(texture)
            assert texture.size()==(1,1)
            assert call(texture.textureFormat)==name
            visible(texture,expected)
        old=e.createImage(1,1,bytes((11,22,33,255)))
        assert old.textureFormat()=="rgba8"
        visible(old,(11,22,33,255))

        # Precompressed DXT1 red block; DXT5 uses an explicit alpha block.
        red=struct.pack("<HHI",0xf800,0,0)
        for name,encoded in (("bc1",red),("bc3",b"\xff\0"+bytes(6)+red)):
            if name in supported:
                texture=e.createTexture(4,4,encoded,name)
                textures.append(texture)
                assert texture.textureFormat()==name and texture.size()==(4,4)
                visible(texture,(255,0,0,255))
                # Non-multiple-of-four image dimensions are legal at level 0.
                texture=e.createTexture(3,2,encoded,name)
                textures.append(texture)
                visible(texture,(255,0,0,255))
                fail(ValueError,e.createTexture,4,4,encoded[:-1],name)
            else:
                fail(RuntimeError,e.createTexture,4,4,encoded,name)

        # DXT1 one-bit alpha / DXT5 full alpha should blend correctly.
        if "bc1" in supported:
            transparent=struct.pack("<HHI",0,0xffff,0xffffffff)
            texture=e.createTexture(4,4,transparent,"bc1")
            textures.append(texture)
            visible(texture,(0,0,0,255))
        if "bc3" in supported:
            alpha=bytes((128,0))+bytes(6)
            texture=e.createTexture(4,4,alpha+red,"bc3")
            textures.append(texture)
            visible(texture,(128,0,0,255))

        fail(ValueError,e.createTexture,0,1,b"","rgba8")
        fail(ValueError,e.createTexture,100000,100000,b"","rgba8")
        fail(ValueError,e.createTexture,1,1,b"","rgba8")
        fail(ValueError,e.createTexture,1,1,bytes(4),"not-a-format")
        fail(ValueError,e.createTexture,1,1,struct.pack("<4e",0,0,float("inf"),1),"rgba16f")
        fail(ValueError,e.createTexture,1,1,struct.pack("<4f",0,0,float("nan"),1),"rgba32f")
        old.unload()
        fail(RuntimeError,old.textureFormat)
    finally:
        e.quit()
    fail(RuntimeError,textures[0].textureFormat)
    fail(RuntimeError,e.textureFormats)


if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/"Compilations"))
    import tre
    verify(tre)
    print("TEXTURE_FORMATS_OK",sys.version.split()[0])
