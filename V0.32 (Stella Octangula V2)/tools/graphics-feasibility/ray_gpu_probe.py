"""Standalone Linux Mesa/EGL proof using exact TRE GPU shader literal.
Run with LIBGL_ALWAYS_SOFTWARE=1 MESA_GL_VERSION_OVERRIDE=3.3 python3 ray_gpu_probe.py.
Synthetic triangle surfaces only; renders to a 65x65 pbuffer.
"""
import ctypes as C
import ctypes.util
from pathlib import Path

E = C.CDLL(ctypes.util.find_library("EGL"))
G = C.CDLL(ctypes.util.find_library("GL"))
P, I, U, F, S = C.c_void_p, C.c_int, C.c_uint, C.c_float, C.c_char_p
def bind(lib, name, result, *args):
    f = getattr(lib, name)
    f.argtypes = args
    f.restype = result
    return f
def arr(*a): return (I*len(a))(*a)
def egl(name, result, *args): return bind(E, "egl"+name, result, *args)
def gl(name, result, *args): return bind(G, "gl"+name, result, *args)

get = egl("GetProcAddress", P, S)
platform = C.CFUNCTYPE(P,U,P,C.POINTER(I))(get(b"eglGetPlatformDisplayEXT"))
display = platform(0x31DD,None,None)
assert display and egl("Initialize",U,P,C.POINTER(I),C.POINTER(I))(display,None,None)
assert egl("BindAPI",U,U)(0x30A2)
cfg = P()
n = I()
assert egl("ChooseConfig",U,P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I))(
    display,arr(0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038),C.byref(cfg),1,C.byref(n)) and n.value==1
size=65
surface=egl("CreatePbufferSurface",P,P,P,C.POINTER(I))(display,cfg,arr(0x3057,size,0x3056,size,0x3038))
context=egl("CreateContext",P,P,P,P,C.POINTER(I))(display,cfg,None,arr(0x3098,3,0x30FB,3,0x30FD,1,0x3038))
current=egl("MakeCurrent",U,P,P,P,P)
assert surface and context and current(display,surface,surface,context)
try:
    print("GL",gl("GetString",S,U)(0x1F02).decode(),"renderer",gl("GetString",S,U)(0x1F01).decode())
    def shader(kind, code):
        sh=gl("CreateShader",U,U)(kind)
        src=S(code)
        gl("ShaderSource",None,U,I,C.POINTER(S),P)(sh,1,C.byref(src),None)
        gl("CompileShader",None,U)(sh)
        ok=I()
        gl("GetShaderiv",None,U,U,C.POINTER(I))(sh,0x8B81,C.byref(ok))
        if not ok.value:
            log=C.create_string_buffer(16384)
            gl("GetShaderInfoLog",None,U,I,P,P)(sh,len(log),None,log)
            raise RuntimeError(log.value.decode())
        return sh
    vs=shader(0x8B31,b"""#version 330 core
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.0-1.0,0,1);}""")
    fs=shader(0x8B30,b"#version 330 core"+Path(__file__).parents[2].joinpath("src/RayShader.h").read_bytes().split(b'R"GLSL(#version 330 core',1)[1].split(b')GLSL"',1)[0])
    prog=gl("CreateProgram",U)()
    attach=gl("AttachShader",None,U,U)
    attach(prog,vs);attach(prog,fs)
    gl("LinkProgram",None,U)(prog)
    ok=I()
    gl("GetProgramiv",None,U,U,C.POINTER(I))(prog,0x8B82,C.byref(ok))
    if not ok.value:
        log=C.create_string_buffer(16384)
        gl("GetProgramInfoLog",None,U,I,P,P)(prog,len(log),None,log)
        raise RuntimeError(log.value.decode())
    gl("UseProgram",None,U)(prog)
    vao=U();gl("GenVertexArrays",None,I,C.POINTER(U))(1,C.byref(vao));gl("BindVertexArray",None,U)(vao)
    tex=U();gl("GenTextures",None,I,C.POINTER(U))(1,C.byref(tex));gl("BindTexture",None,U,U)(0x0DE1,tex)
    param=gl("TexParameteri",None,U,U,I)
    param(0x0DE1,0x2801,0x2600);param(0x0DE1,0x2800,0x2600)
    loc=lambda name:gl("GetUniformLocation",I,U,S)(prog,name.encode())
    def ui(k,v):gl("Uniform1i",None,I,I)(loc(k),v)
    def uf(k,v):gl("Uniform1f",None,I,F)(loc(k),v)
    def u3(k,v):gl("Uniform3f",None,I,F,F,F)(loc(k),*v)
    ui("triangles",0);gl("Uniform2f",None,I,F,F)(loc("imageSize"),size,size)
    u3("origin",(0,0,0));u3("cameraRight",(1,0,0));u3("cameraUp",(0,1,0));u3("cameraForward",(0,0,-1))
    uf("halfHeight",0.5);uf("nearDepth",.1);uf("farDepth",30);uf("ambient",.2)
    u3("light",(0.70710678,0,0.70710678));u3("background",(0,0,1))
    def triangle(a,b,c,color,refl=0,lit=True,casts=True,receives=True):
        def v(x):return (*x,0)
        return (*v(a),*v(b),*v(c),*(0,0,1,0)*3,*color,refl,int(lit),int(casts),int(receives),1)
    white=triangle((-3,-3,-4),(3,-3,-4),(0,3,-4),(1,1,1))
    blocker=triangle((1.7,-.5,-2),(2.3,-.5,-2),(2,.5,-2),(1,0,0))
    mirror=triangle((-3,-3,-4),(3,-3,-4),(0,3,-4),(1,1,1),1,False)
    behind=triangle((-2,-2,2),(2,-2,2),(0,2,2),(1,0,0),0,False)
    def render(tris,shadows=True,bounces=1):
        # One leaf covers all synthetic triangles used in this shader test.
        assert 0<len(tris)<=4
        data=(F*4096)(*(x for t in tris for x in t),-5,-5,-5,1,5,5,5,len(tris))
        ui("endNode",len(tris)*8+2)
        gl("TexImage2D",None,U,I,I,I,I,I,U,U,P)(0x0DE1,0,0x8814,1024,1,0,0x1908,0x1406,data)
        ui("count",len(tris));ui("shadows",shadows);ui("bounces",bounces)
        gl("Viewport",None,I,I,I,I)(0,0,size,size);gl("DrawArrays",None,U,I,I)(4,0,3)
        px=(C.c_ubyte*4)()
        gl("ReadPixels",None,I,I,I,I,U,U,P)(size//2,size//2,1,1,0x1908,0x1401,px)
        assert gl("GetError",U)()==0
        return tuple(px)
    lit=render([white]);dark=render([white,blocker]);disabled=render([white,blocker],False)
    reflect=render([mirror,behind]);miss=render([mirror]);no_bounce=render([mirror,behind],bounces=0)
    print("lit",lit,"shadow",dark,"shadow-disabled",disabled,"reflection",reflect,"miss",miss,"bounce-disabled",no_bounce)
    assert lit[0]>180 and dark[0] in range(49,54) and disabled==lit
    assert reflect==(255,0,0,255) and miss==(0,0,255,255) and no_bounce==(255,255,255,255)
    print("TRE_GPU_RAY_SHADER_OK")
finally:
    current(display,None,None,None)
    egl("DestroyContext",U,P,P)(display,context)
    egl("DestroySurface",U,P,P)(display,surface)
    egl("Terminate",U,P)(display)
