"""Virtual SDL controller and multi-touch smoke test, no real devices required."""
import ctypes as c
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

def verify(e=be,call=lambda f,*a,**k:f(*a,**k)):
    sdl=c.CDLL("SDL2.dll" if sys.platform=="win32" else "libSDL2-2.0.so.0")
    def bind(name,args,ret):
        f=getattr(sdl,name);f.argtypes=args;f.restype=ret;return f
    attach=bind("SDL_JoystickAttachVirtual",[c.c_int,c.c_int,c.c_int,c.c_int],c.c_int)
    detach=bind("SDL_JoystickDetachVirtual",[c.c_int],c.c_int)
    op=bind("SDL_JoystickOpen",[c.c_int],c.c_void_p)
    close=bind("SDL_JoystickClose",[c.c_void_p],None)
    instance=bind("SDL_JoystickInstanceID",[c.c_void_p],c.c_int32)
    setaxis=bind("SDL_JoystickSetVirtualAxis",[c.c_void_p,c.c_int,c.c_int16],c.c_int)
    setbutton=bind("SDL_JoystickSetVirtualButton",[c.c_void_p,c.c_int,c.c_uint8],c.c_int)
    get_window=bind("SDL_GetWindowFromID",[c.c_uint32],c.c_void_p)
    get_title=bind("SDL_GetWindowTitle",[c.c_void_p],c.c_char_p)
    push=bind("SDL_PushEvent",[c.c_void_p],c.c_int)
    class Finger(c.Structure):
        _fields_=[("type",c.c_uint32),("timestamp",c.c_uint32),
                   ("touch",c.c_int64),("finger",c.c_int64),
                   ("x",c.c_float),("y",c.c_float),("dx",c.c_float),
                   ("dy",c.c_float),("pressure",c.c_float),("window",c.c_uint32)]
    class Event(c.Union):
        _fields_=[("finger",Finger),("padding",c.c_uint8*56)]
    def find_window_id(title):
        for n in range(1,512):
            window=get_window(n)
            if window and get_title(window)==title.encode(): return n
        raise AssertionError("no window: "+title)
    def finger_event(kind,finger,x,y,window):
        ev=Event()
        ev.finger=Finger(kind,0,123456789,finger,x,y,0,0,.75,window)
        assert push(c.byref(ev))==1

    # CI windows may not receive desktop focus. Explicitly permit virtual
    # joystick events in this test, not in production engine initialization.
    hint=bind("SDL_SetHint",[c.c_char_p,c.c_char_p],c.c_int)
    hint(b"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS",b"1")
    e.start(96,64,"TRE device test"); e.setFPS(0)
    idx=-1; handle=None
    try:
        baseline=call(e.controllers)
        idx=attach(1,6,21,0)  # SDL_JOYSTICK_TYPE_GAMECONTROLLER
        assert idx>=0,idx
        handle=op(idx)
        assert handle
        ident=instance(handle)
        assert ident>=0
        e.flip()
        assert ident in dict(call(e.controllers)),(baseline,e.controllers())
        assert call(e.controllerAxis,ident,"leftx")==0
        assert not call(e.controllerDown,ident,"a")
        assert not call(e.controllerPressed,ident,"a")
        assert setaxis(handle,0,16383)==0
        assert setbutton(handle,0,1)==0
        e.flip()
        assert .49<call(e.controllerAxis,ident,"leftx")<.51
        assert call(e.controllerDown,ident,"a")
        assert call(e.controllerPressed,ident,"a")
        e.flip()
        assert not e.controllerPressed(ident,"a") and e.controllerDown(ident,"a")
        assert setaxis(handle,0,-32768)==0
        assert setbutton(handle,0,0)==0
        e.flip()
        assert e.controllerAxis(ident,"leftx")==-1 and not e.controllerDown(ident,"a")
        # Virtual devices may not provide rumble: the portable contract is bool.
        assert isinstance(call(e.controllerRumble,ident,0,0,0),bool)
        for f,arg in ((e.controllerAxis,"invalid"),(e.controllerDown,"invalid")):
            try: f(ident,arg)
            except ValueError: pass
            else: raise AssertionError("unknown controller input accepted")
        try: e.controllerRumble(ident,1.1,0,10)
        except ValueError: pass
        else: raise AssertionError("invalid rumble intensity accepted")

        wid=find_window_id("TRE device test")
        assert not call(e.touchPoints)
        finger_event(0x700,1,.25,.5,wid)  # SDL_FINGERDOWN
        finger_event(0x700,2,.5,.75,wid)
        e.flip()
        assert call(e.touchPoints)==[(123456789,1,.25,.5,.75),(123456789,2,.5,.75,.75)]
        finger_event(0x702,1,.75,.25,wid) # SDL_FINGERMOTION
        finger_event(0x701,2,.5,.75,wid)  # SDL_FINGERUP
        e.flip()
        assert e.touchPoints()==[(123456789,1,.75,.25,.75)]
        finger_event(0x701,1,.75,.25,wid)
        e.flip()
        assert not e.touchPoints()
        # Disconnect the virtual controller; its old instance ID is invalid.
        close(handle); handle=None
        assert detach(idx)==0; idx=-1
        e.flip()
        assert ident not in dict(e.controllers())
        try: e.controllerAxis(ident,"leftx")
        except ValueError: pass
        else: raise AssertionError("disconnected controller accepted")
    finally:
        if handle: close(handle)
        if idx>=0: detach(idx)
        e.quit()
    e.start(96,64)
    try:
        assert not e.touchPoints()
        assert ident not in dict(e.controllers())
    finally:
        e.quit()
    print("INPUT_DEVICES_OK")

if __name__=="__main__": verify()
