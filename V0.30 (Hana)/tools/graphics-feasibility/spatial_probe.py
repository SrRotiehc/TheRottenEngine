"""Compare TRE's existing spatial present filters, not temporal upscaling."""
from pathlib import Path
import ctypes
import json
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"Compilations"))
import tre as be

# Desktop OpenGL context; SDL offscreen drivers may lack a readable front
# buffer. In that case report an inconclusive probe, never synthesize pixels.
gl=ctypes.CDLL("opengl32.dll" if sys.platform=="win32" else "libGL.so.1")
GL_FRONT=0x0404
GL_RGBA=0x1908
GL_UNSIGNED_BYTE=0x1401

def read_row(width,y):
    # Read the currently displayed front buffer directly from the engine's
    # selected SDL window after flip(); never capture other windows/desktop.
    gl.glReadBuffer(GL_FRONT)
    row=(ctypes.c_ubyte*(width*4))()
    gl.glReadPixels(0,y,width,1,GL_RGBA,GL_UNSIGNED_BYTE,row)
    error=gl.glGetError()
    if error:
        raise RuntimeError(f"OpenGL front-buffer read failed: 0x{error:x}")
    return [tuple(row[i:i+3]) for i in range(0,len(row),4)]

def main():
    width,height=128,64
    be.start(width,height)
    be.windowResizable(False)
    be.setFPS(0)
    try:
        be.setResolution(32,16)
        be.windowColor((0,0,0))
        assert be.resolution()==(32,16)
        # Caller-supplied 2x1 red/blue fixture, pixel edges deliberately sharp.
        image=be.createImage(2,1,bytes((255,0,0,255,0,0,255,255)))
        hud=be.loadHud(image,size=(32,16),smooth=False,transparent=False)
        output={}
        for smooth in (False,True):
            be.setSmoothing(smooth)
            hud.render()
            be.flip()
            gl.glFinish()
            row=read_row(width,height//2)
            key="linear" if smooth else "nearest"
            output[key]={"center_pixels":row[60:68],
                         "mixed_pixels":sum(r>0 and b>0 and g==0 for r,g,b in row)}
            if row[16]!=(255,0,0) or row[112]!=(0,0,255):
                print(json.dumps({"status":"inconclusive_frontbuffer","renderer":be.gpuName(),"observed":output}))
                return 2
        assert output["nearest"]["mixed_pixels"]==0,output
        assert output["linear"]["mixed_pixels"]>=2,output
        print(json.dumps({"status":"ok","renderer":be.gpuName(),"internal_resolution":[32,16],
                          "window_size":list(be.windowSize()),"pixel_ratio":16,
                          "filters":output,"scope":"single-frame spatial interpolation, no temporal history or new simulation frames"}))
        return 0
    finally:
        be.quit()

if __name__=="__main__":
    raise SystemExit(main())
