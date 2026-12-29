"""Linux/Mesa EGL shader-port audit, not an Android or TRE runtime test.

Usage:
  EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 python tools/android/gles_probe.py
  python tools/android/gles_probe.py "/path/to/V0.32 (Stella Octangula V2)"

No source files are changed. We compile/link only translated built-ins with
TRE_GLES_PROFILE=gles30 or gles32 on an actual GLES context. Passing only
demonstrates shader-language compatibility on this driver; the native API,
resource and Android packaging ports are separate work.
"""
from pathlib import Path
import ctypes as C
import os
import re
import sys

os.environ.setdefault("EGL_PLATFORM","surfaceless")
v=C.c_void_p
i=C.c_int
u=C.c_uint
char=C.c_char_p

def function(lib,name,result,*args):
    f=getattr(lib,name)
    f.restype=result
    f.argtypes=args
    return f

def egl_context():
    egl=C.CDLL("libEGL.so.1")
    get_display=function(egl,"eglGetDisplay",v,v)
    init=function(egl,"eglInitialize",u,v,C.POINTER(i),C.POINTER(i))
    bind=function(egl,"eglBindAPI",u,u)
    choose=function(egl,"eglChooseConfig",u,v,C.POINTER(i),C.POINTER(v),i,C.POINTER(i))
    create_context=function(egl,"eglCreateContext",v,v,v,v,C.POINTER(i))
    create_surface=function(egl,"eglCreatePbufferSurface",v,v,v,C.POINTER(i))
    current=function(egl,"eglMakeCurrent",u,v,v,v,v)
    destroy_surface=function(egl,"eglDestroySurface",u,v,v)
    destroy_context=function(egl,"eglDestroyContext",u,v,v)
    terminate=function(egl,"eglTerminate",u,v)
    get_error=function(egl,"eglGetError",i)
    def checked(value,label):
        if not value:raise RuntimeError(f"{label}: EGL error 0x{get_error():x}")
        return value
    display=checked(get_display(None),"eglGetDisplay")
    major=i();minor=i()
    checked(init(display,C.byref(major),C.byref(minor)),"eglInitialize")
    surface=context=None
    try:
        checked(bind(0x30A0),"eglBindAPI(OpenGL ES)")
        config=v(); count=i()
        attrs=(i*15)(0x3033,1,0x3040,0x40,0x3024,8,0x3023,8,0x3022,8,
                     0x3025,24,0x3021,8,0x3038)
        checked(choose(display,attrs,C.byref(config),1,C.byref(count)) and count.value,"eglChooseConfig")
        context=checked(create_context(display,config,None,(i*5)(0x3098,3,0x30FB,0 if low else 2,0x3038)),
                        "eglCreateContext(OpenGL ES 3.2)")
        surface=checked(create_surface(display,config,(i*5)(0x3057,32,0x3056,32,0x3038)),
                        "eglCreatePbufferSurface")
        checked(current(display,surface,surface,context),"eglMakeCurrent")
    except BaseException:
        if context:destroy_context(display,context)
        if surface:destroy_surface(display,surface)
        terminate(display)
        raise
    def close():
        current(display,None,None,None)
        destroy_surface(display,surface);destroy_context(display,context);terminate(display)
    return close

def literals(path):
    return dict(re.findall(r'\b([A-Za-z_]\w*)\s*=\s*R"GLSL\((.*?)\)GLSL"',path.read_text(),re.S))

def defines(source,*names):
    first,rest=source.split("\n",1)
    return first+"\n"+"".join("#define "+n+"\n" for n in names)+rest

def programs(root):
    mesh=literals(root/"src/Shaders.h")
    for opaque in (False,True):
        for extended in (False,True):
            vertex=mesh["VERTEX_SHADER_SRC"]
            fragment=mesh["FRAGMENT_SHADER_SRC"]
            if opaque:fragment=defines(fragment,"OPAQUE")
            if extended:
                vertex=defines(vertex,"EXTENDED_DEPTH")
                fragment=defines(fragment,"EXTENDED_DEPTH")
            yield f"model opaque={opaque} extended={extended}",vertex,fragment
    hud=literals(root/"tre.cpp")
    hv,hf=hud["HUD_VERTEX_SHADER_SRC"],hud["HUD_FRAGMENT_SHADER_SRC"]
    yield "HUD immediate",hv,hf
    yield "HUD batch",defines(hv,"BATCHED"),defines(hf,"BATCHED")
    if "MASKED" in hv:
        yield "HUD mask",defines(hv,"BATCHED","MASKED"),defines(hf,"BATCHED","MASKED")
    if "CUSTOM_HUD" in hf:
        custom="\nvec4 hudColor(vec4 color,vec2 uv,vec4 params){ return color*params; }\n"
        yield "HUD custom",defines(hv,"BATCHED","MASKED"),defines(hf,"BATCHED","MASKED","CUSTOM_HUD")+custom
    camera=literals(root/"src/CameraShaders.h")
    yield "camera horizontal",camera["vertex"],camera["common"]+camera["horizontal"]
    yield "camera composite",camera["vertex"],camera["common"]+camera["composite"]+camera["builtins"]
    offscreen=re.findall(r'R"GLSL\((.*?)\)GLSL"',(root/"src/Offscreen.h").read_text(),re.S)
    if offscreen:yield "alpha capture",*offscreen[:2]
    for filename in (("Upscaling.h",) if low else ("Upscaling.h","Volume.h")):
        path=root/"src"/filename
        if not path.exists():continue
        raw=literals(path)
        if "vertex" in raw and "fragment" in raw:
            yield filename,raw["vertex"],raw["fragment"]
            if filename=="Upscaling.h":
                yield "bidirectional motion",raw["vertex"],literals(root/"src/MotionFlow.h")["motionFragment"]

def es(source):
    if low:
        return source.replace("#version 330 core","#version 300 es\n#define TRE_CPU_SKINNING_ONLY\nprecision highp float;\nprecision highp int;\nprecision highp sampler2D;",1)
    # The current renderer relies on samplerBuffer, a core feature in ES 3.2.
    # Default highp is necessary for the existing long-range depth precision.
    return re.sub(r'^#version 330 core\b',"""#version 320 es
precision highp float;
precision highp int;
precision highp sampler2D;
precision highp samplerBuffer;""",source,count=1)

def main(root):
    close=egl_context()
    gl=C.CDLL("libGLESv2.so.2")
    string=function(gl,"glGetString",char,u)
    print("Driver:",string(0x1F02).decode(),"/",string(0x8B8C).decode(),"/",string(0x1F01).decode())
    create_shader=function(gl,"glCreateShader",u,u)
    source=function(gl,"glShaderSource",None,u,i,C.POINTER(char),C.POINTER(i))
    compile_shader=function(gl,"glCompileShader",None,u)
    get_shader=function(gl,"glGetShaderiv",None,u,u,C.POINTER(i))
    shader_log=function(gl,"glGetShaderInfoLog",None,u,i,C.POINTER(i),v)
    delete_shader=function(gl,"glDeleteShader",None,u)
    create_program=function(gl,"glCreateProgram",u)
    attach=function(gl,"glAttachShader",None,u,u)
    link=function(gl,"glLinkProgram",None,u)
    get_program=function(gl,"glGetProgramiv",None,u,u,C.POINTER(i))
    program_log=function(gl,"glGetProgramInfoLog",None,u,i,C.POINTER(i),v)
    delete_program=function(gl,"glDeleteProgram",None,u)
    def log(fn,obj):
        report=C.create_string_buffer(8192);fn(obj,len(report),None,report)
        return report.value.decode(errors="replace").strip()
    def build(vertex,fragment):
        shaders=[];program=0
        try:
            for kind,text,label in ((0x8B31,vertex,"vertex"),(0x8B30,fragment,"fragment")):
                shader=create_shader(kind);shaders.append(shader)
                raw=char(text.encode());source(shader,1,C.byref(raw),None);compile_shader(shader)
                status=i();get_shader(shader,0x8B81,C.byref(status))
                if not status.value:return label+": "+log(shader_log,shader)
            program=create_program()
            for shader in shaders:attach(program,shader)
            link(program);status=i();get_program(program,0x8B82,C.byref(status))
            return "" if status.value else "link: "+log(program_log,program)
        finally:
            if program:delete_program(program)
            for shader in shaders:delete_shader(shader)
    try:
        fail=0;count=0
        for name,vertex,fragment in programs(root):
            converted=build(es(vertex),es(fragment))
            print(f"{name}: {profile}={'FAIL' if converted else 'PASS'}")
            if converted:
                print(converted);fail+=1
            count+=1
        print(f"Translated ES shader links: {count-fail}/{count}. No Android runtime claim.")
        return bool(fail)
    finally:close()

profile=os.environ.get("TRE_GLES_PROFILE","gles32")
if profile not in ("gles30","gles32"):raise ValueError("Expected gles30 or gles32")
low=profile=="gles30"
if __name__=="__main__":
    root=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
    sys.exit(main(root))
