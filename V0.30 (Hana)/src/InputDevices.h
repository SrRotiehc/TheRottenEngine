#pragma once
#include <SDL2/SDL.h>
#include <nanobind/nanobind.h>
#include <algorithm>
#include <bitset>
#include <cmath>
#include <map>
#include <stdexcept>
#include <string>
#include <utility>

namespace blue::inputDevices {
namespace py = nanobind;

// Only controller APIs initialize the SDL joystick/gamecontroller subsystem.
// A keyboard/mouse-only game pays no scanning or controller-opening cost.
struct Controller {
    SDL_GameController* handle=nullptr;
    std::bitset<SDL_CONTROLLER_BUTTON_MAX> pressed;
};
inline bool controllerInitialized=false;
inline int previousEventState=SDL_ENABLE;
inline std::map<SDL_JoystickID,Controller> pads;

struct Touch {
    Uint32 window=0;
    float x=0,y=0,pressure=0;
};
inline std::map<std::pair<SDL_TouchID,SDL_FingerID>,Touch> fingers;

inline void discover(int index) {
    if (!SDL_IsGameController(index)) return;
    const auto id=SDL_JoystickGetDeviceInstanceID(index);
    if (id<0 || pads.find(id)!=pads.end()) return;
    auto* handle=SDL_GameControllerOpen(index);
    if (handle) {
        try {
            pads.emplace(id,Controller{handle,{}});
        } catch (...) {
            SDL_GameControllerClose(handle);
            throw;
        }
    }
}

inline void ensureControllers() {
    if (controllerInitialized) return;
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER)!=0)
        throw std::runtime_error(std::string("TRE controllers(): SDL could not initialize game controllers: ")+SDL_GetError());
    controllerInitialized=true;
    previousEventState=SDL_GameControllerEventState(SDL_QUERY);
    SDL_GameControllerEventState(SDL_ENABLE);
    const int count=SDL_NumJoysticks();
    for (int i=0;i<count;++i) discover(i);
}

inline void remove(SDL_JoystickID id) {
    auto found=pads.find(id);
    if (found!=pads.end()) {
        SDL_GameControllerClose(found->second.handle);
        pads.erase(found);
    }
}

inline void clearWindow(Uint32 id) {
    for (auto it=fingers.begin();it!=fingers.end();) {
        if (it->second.window==id) it=fingers.erase(it);
        else ++it;
    }
}

inline void beginFrame() {
    for (auto& entry:pads) entry.second.pressed.reset();
}

// Global device events are handled before the engine's window-event routing.
// Touches retain SDL's window-local normalized coordinates (not HUD scaling).
inline bool event(const SDL_Event& e) {
    switch (e.type) {
    case SDL_CONTROLLERDEVICEADDED:
        if (controllerInitialized) discover(e.cdevice.which);
        return true;
    case SDL_CONTROLLERDEVICEREMOVED:
        if (controllerInitialized) remove(e.cdevice.which);
        return true;
    case SDL_CONTROLLERBUTTONDOWN:{
        auto found=pads.find(e.cbutton.which);
        if (found!=pads.end() && e.cbutton.button<SDL_CONTROLLER_BUTTON_MAX)
            found->second.pressed.set(e.cbutton.button);
        return true;
    }
    case SDL_CONTROLLERBUTTONUP:
    case SDL_CONTROLLERAXISMOTION:
    case SDL_CONTROLLERDEVICEREMAPPED:
        // Held state and axis values come from SDL, not queued snapshots.
        return true;
    case SDL_FINGERMOTION:
    case SDL_FINGERDOWN:
    case SDL_FINGERUP:{
        auto key=std::make_pair(e.tfinger.touchId,e.tfinger.fingerId);
        if (e.type==SDL_FINGERUP) fingers.erase(key);
        else {
            auto id=e.tfinger.windowID;
            // Use keyboard focus only as a fallback when SDL supplies no window.
            if (!id) if (auto* focus=SDL_GetKeyboardFocus()) id=SDL_GetWindowID(focus);
            if (id && SDL_GetWindowFromID(id))
                fingers[key]={id,e.tfinger.x,e.tfinger.y,e.tfinger.pressure};
        }
        return true;
    }
    case SDL_WINDOWEVENT:
        if (e.window.event==SDL_WINDOWEVENT_CLOSE || e.window.event==SDL_WINDOWEVENT_FOCUS_LOST)
            clearWindow(e.window.windowID);
        break; // continue existing window-event handling
    case SDL_APP_WILLENTERBACKGROUND:
        fingers.clear();
        break;
    }
    return false;
}

inline Controller& getController(SDL_JoystickID id) {
    ensureControllers();
    auto found=pads.find(id);
    if (found==pads.end() || !SDL_GameControllerGetAttached(found->second.handle))
        throw py::value_error("TRE invalid or disconnected controller instance ID. Call controllers() to list connected devices.");
    return found->second;
}

inline SDL_GameControllerButton buttonName(const std::string& name) {
    auto button=SDL_GameControllerGetButtonFromString(name.c_str());
    if (button==SDL_CONTROLLER_BUTTON_INVALID || button>=SDL_CONTROLLER_BUTTON_MAX)
        throw py::value_error("TRE invalid controller button name (use SDL names such as a, b, x, y, start, dpup).");
    return button;
}

inline py::list controllers() {
    ensureControllers();
    py::list result;
    for (auto& entry:pads) {
        if (!SDL_GameControllerGetAttached(entry.second.handle)) continue;
        auto name=SDL_GameControllerName(entry.second.handle);
        result.append(py::make_tuple(entry.first,name?name:"Unknown controller"));
    }
    return result;
}

inline double axis(SDL_JoystickID id,const std::string& name) {
    auto value=SDL_GameControllerGetAxisFromString(name.c_str());
    if (value==SDL_CONTROLLER_AXIS_INVALID || value>=SDL_CONTROLLER_AXIS_MAX)
        throw py::value_error("TRE invalid controller axis name (use leftx, lefty, rightx, righty, lefttrigger, righttrigger).");
    const double raw=SDL_GameControllerGetAxis(getController(id).handle,value);
    if (value==SDL_CONTROLLER_AXIS_TRIGGERLEFT || value==SDL_CONTROLLER_AXIS_TRIGGERRIGHT)
        return std::clamp(raw/32767.,0.,1.);
    return raw/(raw<0?32768.:32767.);
}

inline bool down(SDL_JoystickID id,const std::string& name) {
    auto button=buttonName(name);
    return SDL_GameControllerGetButton(getController(id).handle,button)!=0;
}

inline bool pressed(SDL_JoystickID id,const std::string& name) {
    auto button=buttonName(name);
    return getController(id).pressed.test(button);
}

inline bool rumble(SDL_JoystickID id,double low,double high,Uint32 duration) {
    if (!std::isfinite(low) || !std::isfinite(high) || low<0 || low>1 || high<0 || high>1)
        throw py::value_error("TRE controller rumble intensities must be between 0 and 1.");
    return SDL_GameControllerRumble(getController(id).handle,
        Uint16(std::lround(low*65535)),Uint16(std::lround(high*65535)),duration)==0;
}

inline py::list touchPoints(SDL_Window* selected) {
    const auto id=SDL_GetWindowID(selected);
    py::list result;
    for (auto it=fingers.begin();it!=fingers.end();) {
        // Manual closeWindow() may not enqueue a SDL window close event.
        if (!SDL_GetWindowFromID(it->second.window)) {
            it=fingers.erase(it);
            continue;
        }
        const auto& p=it->second;
        if (p.window==id)
            result.append(py::make_tuple(it->first.first,it->first.second,p.x,p.y,p.pressure));
        ++it;
    }
    return result;
}

inline void shutdown() {
    fingers.clear();
    for (auto& entry:pads) SDL_GameControllerClose(entry.second.handle);
    pads.clear();
    if (controllerInitialized) {
        SDL_GameControllerEventState(previousEventState);
        SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
    }
    controllerInitialized=false;
}
}
