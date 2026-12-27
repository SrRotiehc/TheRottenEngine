#pragma once
// Per drawable. History is updated once per simulation frame. The intermediate
// presentation never runs Python, input, physics or the simulation a second time.
void displayFrame(){
    if(!sceneTarget.fbo)return;
    MeasureStage timer{stats.upscaleMs};
    auto& d=get(current).display;
    if(d.interpolate){
        int w=0,h=0;
        SDL_GL_GetDrawableSize(g_window,&w,&h);
        if(w<=0 || h<=0){d.valid=false;return;}
        reconstruction::State restore;
        if(d.previous.width!=w_x || d.previous.height!=w_y){
            d.valid=false;
            d.previous.resize(w_x,w_y,RenderTarget::BlurImage);
        }
        if(d.valid){
            auto rect=presentation(w,h);
            gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,0);
            glViewport(rect.x,rect.y,rect.w,rect.h);
            if(rect.w!=w || rect.h!=h)glClear(GL_COLOR_BUFFER_BIT);
            reconstruction::draw(d.previous.color,sceneTarget.color,w_x,w_y,2,0,.5f,d.motion,true);
            SDL_GL_SwapWindow(g_window);
            ++stats.interpolatedFrames;
        }
        gl.BindFramebuffer(GL_READ_FRAMEBUFFER,sceneTarget.fbo);
        gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,d.previous.fbo);
        gl.BlitFramebuffer(0,0,w_x,w_y,0,0,w_x,w_y,GL_COLOR_BUFFER_BIT,GL_NEAREST);
        d.valid=true;
    }
    presentScene(smoothing);
}

void applyDisplay(Display& d){
    int w=0,h=0;
    SDL_GL_GetDrawableSize(g_window,&w,&h);
    if(w<=0 || h<=0)return;
    int x=d.originalW,y=d.originalH;
    if(d.dynamic){
        x=std::max(1,int(std::round(w*d.scale)));
        y=std::max(1,int(std::round(h*d.scale)));
    }else if(d.interpolate && !x){x=w;y=h;}
    if(x!=sceneTarget.width || y!=sceneTarget.height){
        setResolution(x,y);
        d.valid=false;
    }
}
void adjustDisplay(){
    auto& d=get(current).display;
    if(!d.dynamic){
        if(d.interpolate)applyDisplay(d);
        return;
    }
    // Smooth the asynchronous GPU result, or use render time when queries
    // are unavailable. No glFinish, FPS limiter or final vsync wait here.
    double sample=lastStats.gpuMs>0?lastStats.gpuMs:lastStats.cpuMs;
    if(!(sample>0) || !std::isfinite(sample))return;
    d.average=d.frames?d.average*.88+sample*.12:sample;
    if(++d.frames<24)return;
    d.frames=0;
    double ratio=1000./(d.average*d.target);
    if(ratio<.94 || ratio>1.18)
        d.scale=std::clamp(d.scale*std::clamp(std::sqrt(ratio),.9,1.06),d.minimum,d.maximum);
    applyDisplay(d);
}
Display& displaySettings(){
    checkTextureThread();
    requireWindowView("display settings");
    requirePresentedWindow("display settings");
    if(g_frameStage==FrameStage::Drawing)
        throw std::runtime_error("TRE set display options before drawing.");
    auto& d=get(current).display;
    if(!d.dynamic && !d.interpolate){
        d.originalW=sceneTarget.width;d.originalH=sceneTarget.height;
    }
    return d;
}
void bindDisplay(py::module_& m){
    m.def("setDynamicResolution",[](bool on,double fps,double low,double high){
        if(!(fps>=1 && fps<=1000 && low>=.1 && low<=high && high<=1))
            throw py::value_error("TRE expected 1..1000 FPS and 0.1 <= minScale <= maxScale <= 1.");
        auto& d=displaySettings();
        d.dynamic=on;d.target=fps;d.minimum=low;d.maximum=high;
        d.scale=high;d.frames=0;d.average=0;
        applyDisplay(d);
    },py::arg("on"),py::arg("targetFPS")=60,py::arg("minScale")=.5,py::arg("maxScale")=1.);
    m.def("setFrameInterpolation",[](bool on,std::array<float,2> motion,bool cut){
        if(!std::isfinite(motion[0]) || !std::isfinite(motion[1]))
            throw py::value_error("TRE motion needs finite pixel offsets.");
        auto& d=displaySettings();
        if(on){reconstruction::State state;reconstruction::prepare();}
        if(!on || cut || !d.interpolate)d.valid=false;
        if(!on)d.previous.destroy();
        d.interpolate=on;d.motion=motion;
        applyDisplay(d);
    },py::arg("on"),py::arg("motion")=std::array<float,2>{0,0},py::arg("cut")=false);
}
