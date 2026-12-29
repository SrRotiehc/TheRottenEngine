#pragma once
#include <SDL2/SDL.h>
#include <algorithm>
#include <cstring>
#include <optional>
#include <stdexcept>
#include <string>

namespace blue {
// The OS has one mouse. Only the requested window owns the center lock.
// Resolve the optional SDL 2.0.18 API at runtime: the rest of TRE continues
// to load with SDL 2.0.16 and does not gain a new required import.
class MouseLock {
    using SetRect=int (SDLCALL *)(SDL_Window*, const SDL_Rect*);
    SDL_Window* target=nullptr;
    void* library=nullptr;
    SetRect setRect=nullptr;
    bool wasGrabbed=false, wasRelative=false, fallback=false;
    int width=0,height=0;
    int previousX=0,previousY=0;
    bool previousValid=false;

    bool focused() const {
        return SDL_GetKeyboardFocus()==target || SDL_GetMouseFocus()==target;
    }
    void unloadRect() {
        setRect=nullptr;
        if (library) SDL_UnloadObject(library);
        library=nullptr;
    }
    void resolveRect() {
        // SDL2 Wayland cannot warp a visible cursor to a new position.
        const char* driver=SDL_GetCurrentVideoDriver();
        if (driver && std::strcmp(driver,"wayland")==0) return;
#ifdef _WIN32
        library=SDL_LoadObject("SDL2.dll");
#else
        library=SDL_LoadObject("libSDL2-2.0.so.0");
#endif
        if (library) setRect=reinterpret_cast<SetRect>(SDL_LoadFunction(library,"SDL_SetWindowMouseRect"));
        if (!setRect) { unloadRect(); SDL_ClearError(); }
    }
    bool center(bool force) {
        if (!setRect || !target) return true;
        int w=0,h=0;
        SDL_GetWindowSize(target,&w,&h);
        if (w<=0 || h<=0 || (!force && w==width && h==height)) return true;
        const SDL_Rect rect{w/2,h/2,1,1};
        // X11 refuses a warp when a pointer barrier is active. Drop the
        // previous confinement before centering, then apply the new one.
        // This is needed on the initial lock as well as after resizing.
        if (focused()) {
            SDL_SetWindowMouseGrab(target,SDL_FALSE);
            if (setRect(target,nullptr)<0) return false;
            SDL_WarpMouseInWindow(target,rect.x,rect.y);
        }
        if (setRect(target,&rect)<0) return false;
        width=w; height=h;
        SDL_SetWindowMouseGrab(target,SDL_TRUE);
        return true;
    }
public:
    bool owns(SDL_Window* w) const { return target && target==w; }
    // No option keeps the original release semantics, including an
    // explicitly requested relative mode or existing window grab.
    // An explicit option instead leaves the cursor completely free.
    void release(std::optional<bool> restore=std::nullopt) {
        if (!target) return;
        if (setRect) setRect(target,nullptr);
        if ((restore.has_value() || (fallback && !wasRelative)) && SDL_GetRelativeMouseMode())
            SDL_SetRelativeMouseMode(SDL_FALSE);
        SDL_SetWindowMouseGrab(target,!restore.has_value() && wasGrabbed?SDL_TRUE:SDL_FALSE);
        if (restore.has_value() && focused()) {
            const char* driver=SDL_GetCurrentVideoDriver();
            // On Wayland the compositor owns the absolute cursor position.
            if (driver && std::strcmp(driver,"wayland")!=0) {
                int w=0,h=0;
                SDL_GetWindowSize(target,&w,&h);
                if (w>0 && h>0) {
                    const int x=*restore && previousValid?std::clamp(previousX,0,w-1):w/2;
                    const int y=*restore && previousValid?std::clamp(previousY,0,h-1):h/2;
                    SDL_WarpMouseInWindow(target,x,y);
                }
            }
        }
        unloadRect();
        target=nullptr;
        fallback=wasRelative=wasGrabbed=previousValid=false;
        previousX=previousY=0;
        width=height=0;
    }
    void close(SDL_Window* w) { if (owns(w)) release(); }
    void enable(SDL_Window* w) {
#ifdef __ANDROID__
        throw std::runtime_error("TRE center mouse locking is not supported by the Android backend.");
#endif
        if (owns(w)) return;
        release();
        target=w;
        wasGrabbed=SDL_GetWindowMouseGrab(w)==SDL_TRUE;
        wasRelative=SDL_GetRelativeMouseMode()==SDL_TRUE;
        // Capture the actual window-local position before any centering.
        // Repeated enable calls must not overwrite this saved position.
        if (SDL_GetMouseFocus()==w) {
            SDL_GetMouseState(&previousX,&previousY);
            previousValid=true;
        }
        resolveRect();
        if (setRect && center(true)) return;
        // Unsupported visible confinement: use compositor-managed relative
        // capture, reporting a stable logical center. Do not warp other apps.
        if (setRect) setRect(target,nullptr);
        unloadRect();
        SDL_ClearError();
        fallback=true;
        if (focused() && SDL_SetRelativeMouseMode(SDL_TRUE)<0) {
            const std::string error=SDL_GetError();
            release();
            throw std::runtime_error("TRE setMouseLock() could not lock the mouse: "+error);
        }
    }
    void resize(SDL_Window* w) {
        if (owns(w) && !center(false)) release();
    }
    void focus(SDL_Window* w,bool gained) {
        if (!owns(w)) return;
        if (!fallback) {
            if (gained && !center(true)) release();
        } else if (gained) {
            if (SDL_SetRelativeMouseMode(SDL_TRUE)<0) release();
        } else if (!wasRelative) {
            SDL_SetRelativeMouseMode(SDL_FALSE);
        }
    }
    // An explicit relative-mode request while locked remains active when
    // unlocking. A request to release the mouse clears the center lock.
    void keepRelative(SDL_Window* w) { if (owns(w)) wasRelative=true; }
};
} // namespace blue
