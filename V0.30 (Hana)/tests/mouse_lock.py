"""Center confinement, native SDL rectangle, capture, resize and release."""
import ctypes
import struct
import sys
import time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"Compilations"))
import tre as be

sdl=ctypes.CDLL("SDL2.dll" if sys.platform=="win32" else "libSDL2-2.0.so.0")
sdl.SDL_GetWindowFromID.argtypes=[ctypes.c_uint32]
sdl.SDL_GetWindowFromID.restype=ctypes.c_void_p
sdl.SDL_GetWindowTitle.argtypes=[ctypes.c_void_p]
sdl.SDL_GetWindowTitle.restype=ctypes.c_char_p
sdl.SDL_GetCurrentVideoDriver.restype=ctypes.c_char_p
sdl.SDL_GetMouseFocus.restype=ctypes.c_void_p
sdl.SDL_GetKeyboardFocus.restype=ctypes.c_void_p
sdl.SDL_WarpMouseInWindow.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int]
sdl.SDL_WarpMouseInWindow.restype=None
sdl.SDL_GetMouseState.argtypes=[ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int)]
sdl.SDL_GetMouseState.restype=ctypes.c_uint32
sdl.SDL_GetWindowSize.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_int),ctypes.POINTER(ctypes.c_int)]
sdl.SDL_PushEvent.argtypes=[ctypes.c_void_p]
sdl.SDL_PushEvent.restype=ctypes.c_int
class Rect(ctypes.Structure):
    _fields_=[(n,ctypes.c_int) for n in ("x","y","w","h")]
get_rect=getattr(sdl,"SDL_GetWindowMouseRect",None)
if get_rect:
    get_rect.argtypes=[ctypes.c_void_p]
    get_rect.restype=ctypes.POINTER(Rect)

def find_window(title):
    for i in range(1,256):
        p=sdl.SDL_GetWindowFromID(i)
        if p and sdl.SDL_GetWindowTitle(p)==title.encode():
            return p
    raise AssertionError(title)
def native_rect(window):
    w,h=ctypes.c_int(),ctypes.c_int()
    sdl.SDL_GetWindowSize(window,ctypes.byref(w),ctypes.byref(h))
    rect=get_rect(window)
    assert rect and (rect.contents.x,rect.contents.y,rect.contents.w,rect.contents.h)==(w.value//2,h.value//2,1,1)
    # On a focused native window the real mouse must also be at the center.
    if sdl.SDL_GetMouseFocus()==window and sdl.SDL_GetCurrentVideoDriver() in (b"x11",b"windows"):
        sdl.SDL_PumpEvents()
        x,y=ctypes.c_int(),ctypes.c_int()
        sdl.SDL_GetMouseState(ctypes.byref(x),ctypes.byref(y))
        assert (x.value,y.value)==(w.value//2,h.value//2),(x.value,y.value,w.value,h.value)

def wait_pointer(expected):
    # A native warp may arrive asynchronously through the window server.
    for _ in range(50):
        sdl.SDL_PumpEvents()
        x,y=ctypes.c_int(),ctypes.c_int()
        sdl.SDL_GetMouseState(ctypes.byref(x),ctypes.byref(y))
        if (x.value,y.value)==expected:
            return
        time.sleep(.01)
    raise AssertionError(((x.value,y.value),expected))

def assert_free():
    assert not be.mouseLock() and not be.mouseCap() and not be.mouseGrab()
    if native: assert not get_rect(window)

def push_motion(x,y):
    event=ctypes.create_string_buffer(56)
    struct.pack_into("=I",event,0,0x400)  # SDL_MOUSEMOTION
    struct.pack_into("=ii",event,28,x,y)
    assert sdl.SDL_PushEvent(event)==1
    return be._pollRaw()

be.start(160,120,"Center lock test")
be.setFPS(0)
primary=be.currentWindow()
window=find_window("Center lock test")
driver=sdl.SDL_GetCurrentVideoDriver()
be.setMouseLock(True)
assert be.mouseLock() and be.mousePosXY()==(80,60)
native=bool(get_rect and get_rect(window))
if driver in (b"x11",b"windows") and get_rect:
    assert native, "Expected native center confinement"
if native:
    native_rect(window)
    assert not be.mouseCap()
    assert ("mouse",41,-17) not in push_motion(41,-17)
be.windowSize(240,180)
be.flip()
assert be.mouseLock() and be.mousePosXY()==(120,90)
if native: native_rect(window)
be.setResolution(128,96)
assert be.mousePosXY()==(64,48)

# Relative motion can be requested independently while the center remains fixed.
try:
    be.setMouseCap(True)
except RuntimeError:
    if driver in (b"x11",b"windows"):
        raise
else:
    assert be.mouseLock() and be.mouseCap() and be.mousePosXY()==(64,48)
    assert ("mouse",41,-17) in push_motion(41,-17)
be.setMouseCap(False)
assert not be.mouseLock() and not be.mouseCap() and not be.mouseGrab()
if native: assert not get_rect(window)
be.setMouseLock(True)
be.setMouseGrab(True)
assert not be.mouseLock() and be.mouseGrab()
be.setMouseGrab(False)
be.setMouseLock(True)
be.setMouseLock(False)
assert not be.mouseLock() and not be.mouseGrab()
# Explicit release options always leave the mouse free, even after a
# requested window grab or relative mouse look. Omitted option stays legacy.
for restore in (True,False):
    be.setMouseGrab(True)
    be.setMouseLock(True)
    be.setMouseLock(False,restore=restore)
    assert_free()
    be.setMouseLock(False,restore=restore)  # no active lock: no side effect
    assert_free()
be.setMouseGrab(True)
be.setMouseLock(True)
be.setMouseLock(False)
assert not be.mouseLock() and be.mouseGrab()
be.setMouseGrab(False)

# Verify real window-local pointer positions rather than the centered HUD
# getter. Use a noncentral origin and test repeated enables, resized center,
# and the ability to move away after release.
if native and driver in (b"x11",b"windows") and (sdl.SDL_GetMouseFocus()==window or sdl.SDL_GetKeyboardFocus()==window):
    for restore in (True,False):
        origin=(31,27)
        sdl.SDL_WarpMouseInWindow(window,*origin)
        wait_pointer(origin)
        assert sdl.SDL_GetMouseFocus()==window
        be.setMouseLock(True)
        be.setMouseLock(True)
        native_rect(window)
        be.setMouseCap(True)
        be.setMouseLock(False,restore=restore)
        assert_free()
        w,h=ctypes.c_int(),ctypes.c_int()
        sdl.SDL_GetWindowSize(window,ctypes.byref(w),ctypes.byref(h))
        wait_pointer(origin if restore else (w.value//2,h.value//2))
        sdl.SDL_WarpMouseInWindow(window,11,19)
        wait_pointer((11,19))
    # A resize must use the new center and must not overwrite the saved point.
    sdl.SDL_WarpMouseInWindow(window,31,27)
    wait_pointer((31,27))
    be.setMouseLock(True)
    be.windowSize(200,150)
    be.flip()
    native_rect(window)
    be.setMouseLock(False,restore=True)
    assert_free()
    wait_pointer((31,27))
    be.setMouseLock(True)
    be.windowSize(240,180)
    be.flip()
    be.setMouseLock(False,restore=False)
    assert_free()
    wait_pointer((120,90))
else:
    print("Native pointer placement unavailable on this backend/focus")
be.setMouseLock(True)
secondary=be.createWindow(160,120,"Second lock")
be.useWindow(secondary)
assert not be.mouseLock()
be.setMouseLock(True)
assert be.mouseLock() and be.mousePosXY()==(80,60)
be.closeWindow(secondary)
assert be.currentWindow()==primary and not be.mouseLock()
be.setMouseLock(True)
be.quit()
be.start(160,120)
assert not be.mouseLock()
be.quit()
print("MOUSE_LOCK_OK",driver.decode())
