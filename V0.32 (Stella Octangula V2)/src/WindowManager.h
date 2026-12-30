#pragma once
// One GL context, moved between compatible SDL drawables. GPU resources and
// the simulation are shared. Only inactive views store a copy of render state.
#include "StellaPass.h"
namespace windows {
using Id=std::uint64_t;
struct Display {
    stella::Options saved;
    StellaPass pipeline;
    generation::Timer timer;
    int pressure=0,recovery=0;
    bool explicitEffects=false,readNext=false;
    int testWidth=0,testHeight=0;
    std::vector<char> testPixels;
    void shutdown(){releaseHistory();pipeline.destroy();timer.shutdown();}
    RenderTarget previous,resolved[2];
    int last=0,multiplier=2;
    using Clock=std::chrono::steady_clock;
    Clock::time_point sampleStart{},lastSwap{};
    int samples=0,presents=0,intervalCount=0;
    double realFPS=0,presentFPS=0;
    std::array<double,4> intervals{};
    void swapped(bool real){
        auto now=Clock::now();
        if(lastSwap!=Clock::time_point{} && intervalCount<4)
            intervals[intervalCount++]=std::chrono::duration<double,std::milli>(now-lastSwap).count();
        lastSwap=now;
        if(sampleStart==Clock::time_point{}){sampleStart=now;return;}
        ++presents;
        if(!real)return;
        ++samples;
        double seconds=std::chrono::duration<double>(now-sampleStart).count();
        if(seconds>=.25){
            realFPS=samples/seconds;presentFPS=presents/seconds;
            sampleStart=now;samples=presents=0;
        }
    }
    void resetRates(){
        realFPS=presentFPS=0;
        lastSwap=sampleStart={};
        samples=presents=intervalCount=0;
    }
    float history=.625f;
    void releaseResolved(){for(auto& target:resolved)if(target.fbo)target.destroy();last=0;}
    void releaseHistory(){valid=false;previous.destroy();releaseResolved();}
    bool interpolate=false,dynamic=false,valid=false;
    int filter=0,interpolation=2,drawableW=0,drawableH=0;
    float sharpness=.25f;
    double lastYaw=0,lastPitch=0,lastRoll=0,lastFov=0,lastZoom=1;
    phys::Vec lastEye{};
    int originalW=0,originalH=0,frames=0;
    double target=60,minimum=.5,maximum=1,scale=1,average=0;
    std::array<float,2> motion{};
};
struct State {
    Display display;
    blue::Window properties;
    Camera camera;
    Color background{};
    RenderTarget target;
    effects::Frame effectsFrame;
    FrameStage stage=FrameStage::Pending;
    FrameInput input;
    bool resized=false, closing=false;
    int mouseX=0,mouseY=0;
};
std::unordered_map<Id,State> all;
std::vector<Id> order;
Id current=0,serial=0;
Id registerWindow(blue::Window properties) {
    Id id=++serial;
    auto& state=all[id];
    state.properties=std::move(properties);
    order.push_back(id);
    return id;
}
void start() { current=registerWindow(win); }
State& get(Id id) {
    auto i=all.find(id);
    if (i==all.end()) throw py::value_error("TRE unknown or closed window. Check windows().");
    return i->second;
}
Id bySDL(Uint32 native) {
    if (!native || SDL_GetWindowID(g_window)==native) return current;
    for (Id id:order) if (SDL_GetWindowID(get(id).properties.handle)==native) return id;
    return 0;
}
void select(Id id) {
    requireGL();
    requireWindowView("useWindow()");
    if (id==current) return;
    auto& next=get(id);
    auto& old=get(current);
    finishLayers();
    profileWindow();
    blue::Window::check(SDL_GL_MakeCurrent(next.properties.handle,g_context));
    old.display.saved=std::move(stella::options);
    stella::options=std::move(next.display.saved);
    old.properties=std::move(win);
    old.display.filter=reconstruction::presentationFilter;
    old.display.sharpness=reconstruction::presentationSharpness;
    reconstruction::presentationFilter=next.display.filter;
    reconstruction::presentationSharpness=next.display.sharpness;
    old.camera=g_camera;
    old.background=g_windowColor;
    old.target=sceneTarget;
    std::swap(old.effectsFrame,effects::frame);
    old.stage=g_frameStage;
    old.input=frame.input;
    current=id;
    win=next.properties;
    g_window=win.handle;
    g_camera=next.camera;
    g_windowColor=next.background;
    sceneTarget=next.target;
    std::swap(next.effectsFrame,effects::frame);
    next.target={};
    g_frameStage=next.stage;
    frame.input=next.input;
    if (next.resized) { win.resized(); next.resized=false; }
    updateWindowSize();
    bindScene();
}
Id create(int width,int height,const std::string& title,bool resizable,int monitor,bool bordered) {
    requireGL();
    requireWindowView("createWindow()");
    requirePresentedWindow("createWindow()");
#ifdef TRE_WEB_EXPERIMENT
    throw std::runtime_error("TRE WebGL experiment supports one browser canvas, use render targets for other views.");
#elif defined(__ANDROID__)
    throw std::runtime_error("TRE Android currently supports only the Activity's primary surface.");
#endif
    blue::Window::validate({width,height});
    blue::Window::bounds(monitor);
    auto center=SDL_WINDOWPOS_CENTERED_DISPLAY(monitor);
    blue::Window extra;
    extra.resizable=resizable;
    extra.bordered=bordered;
    extra.handle=SDL_CreateWindow(title.c_str(),center,center,width,height,SDL_WINDOW_OPENGL|
        SDL_WINDOW_SHOWN|(resizable?SDL_WINDOW_RESIZABLE:0)|(bordered?0:SDL_WINDOW_BORDERLESS));
    if (!extra.handle) throw std::runtime_error(std::string("TRE createWindow() failed. ")+SDL_GetError());
    // Check compatibility before exposing the ID. Keep the caller's view selected.
    if (SDL_GL_MakeCurrent(extra.handle,g_context)!=0) {
        std::string error=SDL_GetError();
        SDL_GL_MakeCurrent(g_window,g_context);
        SDL_DestroyWindow(extra.handle);
        throw std::runtime_error("TRE windows need compatible OpenGL pixel formats. "+error);
    }
    if (SDL_GL_MakeCurrent(g_window,g_context)!=0) {
        std::string error=SDL_GetError();
        SDL_DestroyWindow(extra.handle);
        throw std::runtime_error("TRE createWindow() could not restore the original OpenGL context. "+error);
    }
    return registerWindow(std::move(extra));
}
void shutdown() {
    for(auto& entry:all)entry.second.display.shutdown();
    stella::options={};stella::threads=1;stella::collecting=false;
    for (auto& entry:all) if (entry.first!=current) {
        entry.second.effectsFrame.destroy();
        entry.second.target.destroy();
        SDL_DestroyWindow(entry.second.properties.handle);
    }
    all.clear();
    order.clear();
    current=0;
}
void close(Id id) {
    requireWindowView("closeWindow()");
    auto& state=get(id);
    if (all.size()==1) { frame.stopped=true; engineQuit(); return; }
    if (id==current) select(order.front()==id?order[1]:order.front());
    centerLock.close(state.properties.handle);
    state.display.shutdown();
    state.effectsFrame.destroy();
    state.target.destroy();
    SDL_DestroyWindow(state.properties.handle);
    all.erase(id);
    order.erase(std::find(order.begin(),order.end(),id));
}
#include "Display.h"
void presentOthers() {
    if (order.size()<=1) return;
    const auto saved=current;
    for (auto id:order) {
        if (id==saved || get(id).stage==FrameStage::Pending) continue;
        select(id);
        effects::finish();
        displayFrame(false);
        SDL_GL_SwapWindow(g_window);
        get(id).display.swapped(true);
        g_frameStage=FrameStage::Pending;
    }
    select(saved);
}
void handleCloses() {
    for (std::size_t i=order.size();i>0;--i) {
        Id id=order[i-1];
        if (!get(id).closing) continue;
        if (all.size()==1) { frame.stopped=true; break; }
        close(id);
    }
}
void bind(py::module_& m) {
    bindDisplay(m);
    m.def("createWindow",&create,py::arg("width")=960,py::arg("height")=540,
          py::arg("title")="TheRottenEngine",py::arg("resizable")=false,
          py::arg("monitor")=0,py::arg("bordered")=true);
    m.def("currentWindow",[](){requireGL();return current;});
    m.def("windows",[](){return order;});
    m.def("windowOpen",[](Id id){return all.count(id)!=0;},py::arg("window"));
    m.def("useWindow",&select,py::arg("window"));
    m.def("closeWindow",&close,py::arg("window"));
    m.def("windowTitle",[](){requireGL();return std::string(SDL_GetWindowTitle(g_window));});
    m.def("windowFocused",[](){requireGL();return !offscreenOnly && SDL_GetKeyboardFocus()==g_window;});
}
} // namespace windows

void captureStellaUI(){
    auto& pass=windows::get(windows::current).display.pipeline;
    reconstruction::State restore;
    pass.ui.resize(w_x,w_y,RenderTarget::BlurImage);
    pass.ui.bind();
    if(!pass.hasUI){
        glClearColor(0,0,0,0);
        glClear(GL_COLOR_BUFFER_BIT);
    }
    struct Scope{
        Scope(){stella::collecting=true;}
        ~Scope(){stella::collecting=false;}
    } scope;
    drainLayer(1);
    drainLayer(2);
    pass.hasUI=true;
}
