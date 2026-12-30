#pragma once
// One history per drawable, updated only from real frames. Both optional
// effects consume the same flow field. No Python or simulation during a swap.
// A positive cap applies to real frames. Divide the same absolute deadline
// between swaps. Do not add sleeps to vsync, uncapped or secondary views.
using PresentationClock=std::chrono::steady_clock;
auto slotDeadline(int index,int count){
    auto seconds=std::chrono::duration<double>((double(index)/count)/g_targetFps);
    return g_nextFrame+std::chrono::duration_cast<PresentationClock::duration>(seconds);
}
bool paceEnabled(bool primary){
#ifdef TRE_WEB_EXPERIMENT
    return false;
#else
    return primary && g_targetFps>0;
#endif
}
void displayFrame(bool primary=true){
    auto& d=get(current).display;
    d.intervalCount=0;
    if(!sceneTarget.fbo){d.valid=false;d.releaseResolved();return;}
    MeasureStage timer{stats.upscaleMs};
    const bool enhanced=stella::advanced() && sceneTarget.motion;
    const bool hybrid=enhanced && d.interpolate && d.interpolation==10;
    if(d.interpolate){
        d.timer.poll();
        stats.frameGenGpuMs=d.timer.measured;
    }
    if(hybrid){
        // Hysteresis: keep fast native warp for at least 45 good frames
        // after persistent missed slots or expensive optical estimation.
        double budget=1000./(g_targetFps>0?g_targetFps:60)/d.multiplier;
        if(!stella::options.adaptive)d.pressure=d.recovery=0;
        else if(lastStats.skippedFrames || d.timer.measured>budget*.7){
            d.pressure=std::min(4,d.pressure+1);d.recovery=0;
        }else if(d.pressure>0 && ++d.recovery>=45)d.pressure=d.recovery=0;
        // Never select a vector-only pass without tracked geometry.
        // Otherwise all untracked pixels could copy the current frame.
        stats.genQuality=d.pressure<3 || stella::options.now.empty() || stella::options.before.empty()?1:0;
    }
    const bool requested=reconstruction::presentationFilter==reconstruction::Temporal;
    if(!enhanced && !requested && !d.interpolate){presentScene(smoothing);return;}
    int w=0,h=0;
    SDL_GL_GetDrawableSize(g_window,&w,&h);
    if(w<=0 || h<=0){d.valid=false;return;}
    const auto rect=presentation(w,h);
    const bool temporal=requested && rect.w>=w_x && rect.h>=w_y &&
                        (rect.w>w_x || rect.h>w_y);
    const bool pyramid=d.interpolate && reconstruction::hierarchical(d.interpolation);
    const bool flow=d.interpolate && (reconstruction::usesFlow(d.interpolation) || (hybrid && stats.genQuality==1));
    if(!temporal){
        d.releaseResolved();
        if(!enhanced && !d.interpolate){d.releaseHistory();presentScene(smoothing);return;}
    }
    {
        reconstruction::State restore(temporal || flow || enhanced,hybrid);
        if(d.previous.width!=w_x || d.previous.height!=w_y || bool(d.previous.motion)!=enhanced){
            d.valid=false;
            d.previous.resize(w_x,w_y,RenderTarget::Scene);
        }
        if(d.valid && (w!=d.drawableW || h!=d.drawableH))d.valid=false;
        if(temporal && !d.resolved[d.last].color)d.valid=false;
        if(d.valid && (enhanced || temporal || flow || d.interpolation==4)){
            auto discontinuity=[](double a,double b){return std::abs(std::remainder(a-b,360.))>35;};
            if(discontinuity(d.lastYaw,g_camera.yaw) || discontinuity(d.lastPitch,g_camera.pitch) ||
               discontinuity(d.lastRoll,g_camera.roll) || std::abs(d.lastFov-g_camera.fov)>15 ||
               std::abs(d.lastZoom-g_camera.zoom)>.2*std::max(.001,d.lastZoom))
                d.valid=false;
            for(int k=0;k<3;k++)if(std::abs(g_camera.pos[k]-d.lastEye[k])>32)d.valid=false;
        }
        if(!d.valid)++stats.historyResets;
        if(enhanced)d.pipeline.finish(d.previous,d.valid);
        d.lastEye=g_camera.pos;d.lastYaw=g_camera.yaw;d.lastPitch=g_camera.pitch;
        d.lastRoll=g_camera.roll;d.lastFov=g_camera.fov;d.lastZoom=g_camera.zoom;
        d.drawableW=w;d.drawableH=h;
        const bool accumulate=temporal && d.valid && d.history>0;
        std::shared_ptr<Canvas> field,paths;
        const int count=d.multiplier;
        auto late=[&](int slot){
            // Skip a stale slot when less than half of its interval remains.
            return paceEnabled(primary) && PresentationClock::now()>=slotDeadline(2*slot+1,2*count);
        };
        if(d.valid && ((flow && !late(count-1)) || accumulate)){
            generation::Sample elapsed(flow?&d.timer:nullptr);
            double temporalOnly=0;
            MeasureStage generation{flow?stats.frameGenMs:temporalOnly};
            field=reconstruction::estimate(d.previous.color,sceneTarget.color,w_x,w_y,
                                           flow?d.motion:std::array<float,2>{0,0},true,pyramid);
        }
        auto output=[&](){
            gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,0);
            glViewport(rect.x,rect.y,rect.w,rect.h);
            if(rect.w!=w || rect.h!=h){
                glDisable(GL_SCISSOR_TEST);
                glColorMask(GL_TRUE,GL_TRUE,GL_TRUE,GL_TRUE);
                glClearColor(0,0,0,1);
                glClear(GL_COLOR_BUFFER_BIT);
            }
        };
        if(d.valid && d.interpolate){
            // Gather once per real pair, never for temporal-only frames.
            if(field && d.interpolation==reconstruction::Cascade && !late(count-1)){
                generation::Sample elapsed(&d.timer);
                MeasureStage generation{stats.frameGenMs};
                paths=reconstruction::trajectories(*field);
            }
            for(int slot=1;slot<count;++slot){
                if(late(slot) || (flow && !field)){++stats.skippedFrames;continue;}
                {
                    generation::Sample elapsed(&d.timer);
                    MeasureStage generation{stats.frameGenMs};
                    output();
                    reconstruction::draw(d.previous.color,sceneTarget.color,w_x,w_y,hybrid && !flow?11:d.interpolation,
                                         0,float(slot)/count,d.motion,true,flow?field->image->id:0,
                                         paths?paths->image->id:0,0,false,
                                         hybrid?d.previous.motion:0,hybrid?sceneTarget.motion:0);
                    if(enhanced)d.pipeline.composite(rect);
                }
                if(d.readNext){
                    // Explicit testing only, outside both submission and GPU timers.
                    d.readNext=false;
                    d.testWidth=rect.w;d.testHeight=rect.h;
                    d.testPixels.resize(size_t(rect.w)*rect.h*4);
                    GLint source=0;glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&source);
                    gl.BindFramebuffer(GL_READ_FRAMEBUFFER,0);
                    glReadPixels(rect.x,rect.y,rect.w,rect.h,GL_RGBA,GL_UNSIGNED_BYTE,d.testPixels.data());
                    gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(source));
                }
                if(paceEnabled(primary)){
                    glFlush();
                    auto deadline=slotDeadline(slot,count);
                    if(PresentationClock::now()<deadline){
                        SwapWait guard;
                        MeasureStage wait{stats.framePacingMs};
                        py::gil_scoped_release release;
                        blue::waitForFrame(deadline);
                    }
                }
                {
                    MeasureStage swapTime{stats.intermediateSwapMs};
                    SDL_GL_SwapWindow(g_window);
                }
                d.swapped(false);
                ++stats.interpolatedFrames;
            }
        }
        if(temporal){
            auto& result=d.resolved[1-d.last];
            result.resize(rect.w,rect.h,RenderTarget::BlurImage);
            result.bind();
            reconstruction::draw(sceneTarget.color,d.previous.color,w_x,w_y,
                                 accumulate?reconstruction::Temporal:1,reconstruction::presentationSharpness,
                                 0,{0,0},true,accumulate?field->image->id:0,d.resolved[d.last].color,d.history,pyramid);
            output();
            gl.BlitFramebuffer(0,0,rect.w,rect.h,rect.x,rect.y,rect.x+rect.w,rect.y+rect.h,
                               GL_COLOR_BUFFER_BIT,GL_NEAREST);
            d.last=1-d.last;
        }

    }
    if(temporal)gl.BindFramebuffer(GL_FRAMEBUFFER,0);
    else presentScene(smoothing);
    if(enhanced){
        d.pipeline.composite(rect);
        d.pipeline.hasUI=false;
    }
    // The next real draw clears its own depth and color. Keep this scene as
    // history without a full-size color copy, even at native resolution.
    std::swap(sceneTarget,d.previous);
    d.valid=true;
}

void applyDisplay(Display& d){
    int w=0,h=0;
    SDL_GL_GetDrawableSize(g_window,&w,&h);
    if(w<=0 || h<=0)return;
    int x=d.originalW,y=d.originalH;
    if(d.dynamic){
        x=std::max(1,int(std::round(w*d.scale)));
        y=std::max(1,int(std::round(h*d.scale)));
    }else if((d.interpolate || stella::advanced()) && !x){x=w;y=h;}
    if(x!=sceneTarget.width || y!=sceneTarget.height || bool(sceneTarget.motion)!=stella::advanced() || sceneTarget.hdr!=stella::options.hdr){
        setResolution(x,y);
        d.valid=false;
    }
}
// Public overrides take precedence over compatibility presets. Internal
// resizes in applyDisplay must leave the adaptive controller enabled.
void manualResolution(int width,int height){
    setResolution(width,height);
    if(offscreenOnly)return;
    auto& d=get(current).display;
    d.dynamic=false;
    d.originalW=width;
    d.originalH=height;
    d.valid=false;
    d.frames=0;
    d.average=0;
    if(!width && (d.interpolate || stella::advanced()))applyDisplay(d);
}
void adjustDisplay(){
    auto& d=get(current).display;
    if(!d.dynamic){
        if(d.interpolate || stella::advanced())applyDisplay(d);
        return;
    }
    // Some software drivers time only the queued GPU work, while the
    // final blit blocks on the CPU. Do not count overlapping work twice.
    const double cpu=lastStats.cpuMs-lastStats.intermediateSwapMs;
    const double sample=lastStats.framePacingMs>0?cpu:std::max(lastStats.gpuMs,cpu);
    if(!(sample>0) || !std::isfinite(sample))return;
    d.average=d.average>0?d.average*.88+sample*.12:sample;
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
    if(!d.dynamic && !d.interpolate && !stella::advanced()){
        d.originalW=sceneTarget.width;d.originalH=sceneTarget.height;
    }
    return d;
}
void checkStella(){
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_GLES_BACKEND)
    throw py::value_error("Stella temporal rendering requires desktop OpenGL");
#else
    if(glCaps.drawBuffers<3 || glCaps.colorAttachments<3 || glCaps.textureUnits<6)
        throw std::runtime_error("Stella needs three draw buffers and six texture units");
#endif
}
void changeStella(Display& d,stella::Options next){
    if(next.active)checkStella();
    auto old=std::move(stella::options);
    stella::options=std::move(next);
    try{
        if(stella::advanced())d.pipeline.prepare();
        applyDisplay(d);
    }catch(...){stella::options=std::move(old);throw;}
    d.releaseHistory();
    if(!stella::advanced())d.pipeline.destroy();
    d.pressure=d.recovery=0;
}
void bindDisplay(py::module_& m){
    m.def("_readNextGenerated",[](){
        auto& d=displaySettings();
        d.readNext=true;
        d.testWidth=d.testHeight=0;
        d.testPixels.clear();
    });
    m.def("_generatedRGBA",[](){
        auto& d=get(current).display;
        return py::make_tuple(d.testWidth,d.testHeight,py::bytes(d.testPixels.data(),d.testPixels.size()));
    });
    m.def("_stellaEffects",[](bool hdr,bool taa,float ao,float reflection,float exposure,bool adaptive){
        auto& d=displaySettings();
        stella::Options s;
        s.hdr=hdr;s.taa=taa;s.ao=ao;s.reflection=reflection;s.exposure=exposure;s.adaptive=adaptive;
        bool requested=hdr || taa || ao>0 || reflection>0;
        s.active=requested || (d.interpolate && d.interpolation==10);
        changeStella(d,std::move(s));
        d.explicitEffects=requested;
    });
    m.def("setUpscaling",[](const std::string& mode,float sharpness,float history,bool cut){
        reconstruction::unit(history,"setUpscaling() history");
        const int old=reconstruction::presentationFilter;
        const float amount=reconstruction::presentationSharpness;
        reconstruction::configure(mode,sharpness);
        auto& d=get(current).display;
        if(cut || old!=reconstruction::presentationFilter || amount!=sharpness || history!=d.history)
            d.valid=false;
        d.history=history;
        if(reconstruction::presentationFilter!=reconstruction::Temporal){
            d.releaseResolved();
            if(!d.interpolate)d.releaseHistory();
        }
    },py::arg("mode")="bilinear",py::arg("sharpness")=.25f,py::kw_only(),
       py::arg("history")=.625f,py::arg("cut")=false);
    m.def("setDynamicResolution",[](bool on,double fps,double low,double high){
        if(!(fps>=1 && fps<=1000 && low>=.1 && low<=high && high<=1))
            throw py::value_error("TRE expected 1..1000 FPS and 0.1 <= minScale <= maxScale <= 1.");
        auto& d=displaySettings();
        d.dynamic=on;d.target=fps;d.minimum=low;d.maximum=high;
        d.scale=high;d.frames=0;d.average=0;
        applyDisplay(d);
    },py::arg("on"),py::arg("targetFPS")=60,py::arg("minScale")=.5,py::arg("maxScale")=1.);
    m.def("setFrameInterpolation",[](bool on,std::array<float,2> motion,bool cut,const std::string& mode,int multiplier){
        if(multiplier<2 || multiplier>4)throw py::value_error("TRE multiplier must be 2, 3 or 4.");
        const int op=mode=="hybrid"?10:reconstruction::interpolation(mode);
        if(on && op==10)checkStella();
        if(!std::isfinite(motion[0]) || !std::isfinite(motion[1]))
            throw py::value_error("TRE motion needs finite pixel offsets.");
        auto& d=displaySettings();
        if(on){
            reconstruction::State state;
            reconstruction::prepare();
            if(reconstruction::usesFlow(op))reconstruction::prepareFlow();
            if(op==reconstruction::Cascade)reconstruction::prepareTrajectories();
        }
        bool extra=d.explicitEffects || (on && op==10);
        if(extra!=stella::advanced()){
            stella::Options next;
            next.active=extra;
            next.adaptive=stella::options.adaptive;
            changeStella(d,std::move(next));
        }
        if(cut || on!=d.interpolate || (on && d.interpolation!=op))d.valid=false;
        if(on!=d.interpolate || multiplier!=d.multiplier || op!=d.interpolation)d.resetRates();
        d.multiplier=multiplier;
        d.interpolation=op;
        if(!on && !stella::advanced() && reconstruction::presentationFilter!=reconstruction::Temporal)d.releaseHistory();
        d.interpolate=on;d.motion=motion;
        applyDisplay(d);
    },py::arg("on"),py::arg("motion")=std::array<float,2>{0,0},py::arg("cut")=false,py::arg("mode")="blend",
       py::kw_only(),py::arg("multiplier")=2);
}
