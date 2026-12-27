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
#include <vector>

namespace blue::inputDevices {
namespace py = nanobind;

// Only controller APIs initialize the SDL joystick/gamecontroller subsystem.
// A keyboard/mouse-only game pays no scanning or controller-opening cost.
struct Controller {
    SDL_GameController* handle=nullptr;
    std::bitset<SDL_CONTROLLER_BUTTON_MAX> pressed;
    std::bitset<2> sensors;
};
inline bool controllerInitialized=false;
inline int previousEventState=SDL_ENABLE;
inline std::map<SDL_JoystickID,Controller> pads;

struct Touch {
    Uint32 window=0;
    float x=0,y=0,pressure=0;
};
using TouchKey=std::pair<SDL_TouchID,SDL_FingerID>;
inline std::map<TouchKey,Touch> fingers,previousFingers;
inline bool sensorInitialized=false;
inline std::map<SDL_SensorID,SDL_Sensor*> openSensors;

inline void closeController(Controller& pad) {
    if (pad.sensors.test(0)) SDL_GameControllerSetSensorEnabled(pad.handle,SDL_SENSOR_ACCEL,SDL_FALSE);
    if (pad.sensors.test(1)) SDL_GameControllerSetSensorEnabled(pad.handle,SDL_SENSOR_GYRO,SDL_FALSE);
    SDL_GameControllerClose(pad.handle);
}

inline void discover(int index) {
    if (!SDL_IsGameController(index)) return;
    const auto id=SDL_JoystickGetDeviceInstanceID(index);
    if (id<0 || pads.find(id)!=pads.end()) return;
    auto* handle=SDL_GameControllerOpen(index);
    if (handle) {
        try {
            pads.emplace(id,Controller{handle,{},{}});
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
        closeController(found->second);
        pads.erase(found);
    }
}

inline void clearWindow(Uint32 id) {
    for (auto* map:{&fingers,&previousFingers})
        for (auto it=map->begin();it!=map->end();) {
            if (it->second.window==id) it=map->erase(it);
            else ++it;
        }
}

inline void beginFrame() {
    for (auto& entry:pads) entry.second.pressed.reset();
    previousFingers=fingers;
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
        if (e.type==SDL_FINGERDOWN || e.type==SDL_FINGERUP) previousFingers.erase(key);
        if (e.type==SDL_FINGERUP) fingers.erase(key);
        else {
            auto id=e.tfinger.windowID;
            // Use keyboard focus only as a fallback when SDL supplies no window.
            if (!id) if (auto* focus=SDL_GetKeyboardFocus()) id=SDL_GetWindowID(focus);
#ifdef __ANDROID__
            // SDL's touchscreen may report no ID when Android has no keyboard
            // focus. There is exactly one supported Activity surface.
            if(!id)if(auto* current=SDL_GL_GetCurrentWindow())id=SDL_GetWindowID(current);
#endif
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
        previousFingers.clear();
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

// Compare exactly two stable fingers from the same device and window across
// the last flip. Distances/angles use window pixel aspect ratio; centers and
// translation remain normalized. The first frame (or a changed finger pair)
// yields no delta, preventing a sudden zoom when fingers are replaced.
inline py::list touchGestures(SDL_Window* selected) {
    const auto id=SDL_GetWindowID(selected);
    int width=0,height=0;
    SDL_GetWindowSize(selected,&width,&height);
    py::list result;
    if (width<1 || height<1) return result;
    using Entry=std::pair<TouchKey,Touch>;
    auto group=[id](const auto& map) {
        std::map<SDL_TouchID,std::vector<Entry>> devices;
        for (const auto& entry:map) {
            if (entry.second.window==id)
                devices[entry.first.first].push_back(entry);
        }
        return devices;
    };
    auto now=group(fingers),previous=group(previousFingers);
    for (const auto& entry:now) {
        const auto& a=entry.second;
        auto it=previous.find(entry.first);
        if (a.size()!=2 || it==previous.end() || it->second.size()!=2) continue;
        const auto& b=it->second;
        if (a[0].first!=b[0].first || a[1].first!=b[1].first) continue;
        const auto& p=a[0].second; const auto& q=a[1].second;
        const auto& u=b[0].second; const auto& v=b[1].second;
        double x=(double(p.x)+q.x)*.5,y=(double(p.y)+q.y)*.5;
        double dx=x-(double(u.x)+v.x)*.5,dy=y-(double(u.y)+v.y)*.5;
        double ax=(double(q.x)-p.x)*width,ay=(double(q.y)-p.y)*height;
        double bx=(double(v.x)-u.x)*width,by=(double(v.y)-u.y)*height;
        const double oldLength=std::hypot(bx,by),newLength=std::hypot(ax,ay);
        if (!std::isfinite(oldLength) || !std::isfinite(newLength) ||
            oldLength<1e-6 || newLength<1e-6) continue;
        const double rotation=std::atan2(ay*bx-ax*by,ax*bx+ay*by)*180./3.14159265358979323846;
        result.append(py::make_tuple(entry.first,x,y,dx,dy,newLength/oldLength,rotation));
    }
    return result;
}

inline SDL_SensorType sensorType(const std::string& name) {
    if (name=="accelerometer") return SDL_SENSOR_ACCEL;
    if (name=="gyroscope") return SDL_SENSOR_GYRO;
    throw py::value_error("TRE sensor type must be accelerometer or gyroscope.");
}
inline bool supportedSensor(SDL_SensorType type) {
    return type==SDL_SENSOR_ACCEL || type==SDL_SENSOR_GYRO;
}
inline const char* sensorName(SDL_SensorType type) {
    return type==SDL_SENSOR_ACCEL?"accelerometer":"gyroscope";
}
inline std::size_t sensorIndex(SDL_SensorType type) { return type==SDL_SENSOR_ACCEL?0:1; }

inline py::list controllerSensors(SDL_JoystickID id) {
    auto& pad=getController(id);
    py::list result;
    for (auto type:{SDL_SENSOR_ACCEL,SDL_SENSOR_GYRO})
        if (SDL_GameControllerHasSensor(pad.handle,type))
            result.append(sensorName(type));
    return result;
}

inline void setControllerSensor(SDL_JoystickID id,const std::string& name,bool enabled) {
    const auto type=sensorType(name);
    auto& pad=getController(id);
    if (!SDL_GameControllerHasSensor(pad.handle,type))
        throw py::value_error("TRE controller does not provide this sensor. Call controllerSensors(id).");
    const auto index=sensorIndex(type);
    if (pad.sensors.test(index)==enabled) return;
    if (SDL_GameControllerSetSensorEnabled(pad.handle,type,enabled?SDL_TRUE:SDL_FALSE)!=0)
        throw std::runtime_error(std::string("TRE controller sensor enable/disable failed: ")+SDL_GetError());
    pad.sensors.set(index,enabled);
}
inline py::tuple controllerSensorData(SDL_JoystickID id,const std::string& name) {
    const auto type=sensorType(name);
    auto& pad=getController(id);
    if (!SDL_GameControllerHasSensor(pad.handle,type))
        throw py::value_error("TRE controller does not provide this sensor. Call controllerSensors(id).");
    if (!pad.sensors.test(sensorIndex(type)))
        throw std::runtime_error("TRE controller sensor is not enabled. Call setControllerSensor(id,type,True) first.");
    float values[3]={};
    if (SDL_GameControllerGetSensorData(pad.handle,type,values,3)!=0)
        throw std::runtime_error(std::string("TRE controller sensor read failed: ")+SDL_GetError());
    return py::make_tuple(values[0],values[1],values[2]);
}

inline void ensureSensors() {
    if (sensorInitialized) return;
    if (SDL_InitSubSystem(SDL_INIT_SENSOR)!=0)
        throw std::runtime_error(std::string("TRE deviceSensors(): SDL sensor subsystem unavailable: ")+SDL_GetError());
    sensorInitialized=true;
}
inline int sensorDeviceIndex(SDL_SensorID id) {
    const int count=SDL_NumSensors();
    for (int i=0;i<count;++i)
        if (SDL_SensorGetDeviceInstanceID(i)==id && supportedSensor(SDL_SensorGetDeviceType(i))) return i;
    return -1;
}
inline py::list deviceSensors() {
    ensureSensors();
    py::list result;
    const int count=SDL_NumSensors();
    for (int i=0;i<count;++i) {
        const auto type=SDL_SensorGetDeviceType(i);
        const auto id=SDL_SensorGetDeviceInstanceID(i);
        if (!supportedSensor(type) || id<0) continue;
        const auto* name=SDL_SensorGetDeviceName(i);
        result.append(py::make_tuple(id,sensorName(type),name?name:"Unknown sensor"));
    }
    return result;
}
inline void setSensor(SDL_SensorID id,bool enabled) {
    ensureSensors();
    auto found=openSensors.find(id);
    if (!enabled && found!=openSensors.end()) {
        SDL_SensorClose(found->second);
        openSensors.erase(found);
        return;
    }
    const int index=sensorDeviceIndex(id);
    if (index<0) throw py::value_error("TRE device sensor unavailable. Call deviceSensors() for supported devices.");
    if (!enabled || found!=openSensors.end()) return;
    auto* sensor=SDL_SensorOpen(index);
    if (!sensor) throw std::runtime_error(std::string("TRE device sensor open failed: ")+SDL_GetError());
    try { openSensors.emplace(id,sensor); }
    catch (...) { SDL_SensorClose(sensor); throw; }
}
inline py::tuple sensorData(SDL_SensorID id) {
    ensureSensors();
    if (sensorDeviceIndex(id)<0)
        throw py::value_error("TRE device sensor unavailable. Call deviceSensors() for supported devices.");
    auto found=openSensors.find(id);
    if (found==openSensors.end())
        throw std::runtime_error("TRE device sensor is not enabled. Call setSensor(id,True) first.");
    float values[3]={};
    SDL_SensorUpdate();
    if (SDL_SensorGetData(found->second,values,3)!=0)
        throw std::runtime_error(std::string("TRE device sensor read failed: ")+SDL_GetError());
    return py::make_tuple(values[0],values[1],values[2]);
}

inline void shutdown() {
    fingers.clear();
    previousFingers.clear();
    for (auto& entry:openSensors) SDL_SensorClose(entry.second);
    openSensors.clear();
    if (sensorInitialized) SDL_QuitSubSystem(SDL_INIT_SENSOR);
    sensorInitialized=false;
    for (auto& entry:pads) closeController(entry.second);
    pads.clear();
    if (controllerInitialized) {
        SDL_GameControllerEventState(previousEventState);
        SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
    }
    controllerInitialized=false;
}
}
