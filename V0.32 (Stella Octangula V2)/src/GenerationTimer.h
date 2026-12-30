#pragma once
// Timestamp pairs can run inside the whole-frame GL_TIME_ELAPSED query.
// A missing sample is -1. Do not stall for a late query or count the swap wait.
namespace generation {
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
using Stamp=void (APIENTRY *)(GLuint,GLenum);
struct Timer {
    Stamp stamp=nullptr;
    struct Slot { GLuint id[8]{}; int count=0; std::uint64_t serial=0; };
    Slot ring[6]{};
    Slot* active=nullptr;
    std::uint64_t serial=0,latest=0;
    bool checked=false;
    double measured=-1;
    void poll(){
        active=nullptr;
        if(!checked){
            checked=true;
            if(glCaps.timerBits)stamp=reinterpret_cast<Stamp>(SDL_GL_GetProcAddress("glQueryCounter"));
        }
        if(!stamp)return;
        for(auto& slot:ring){
            if(slot.count){
                GLuint ready=0;
                gl.GetQueryObjectuiv(slot.id[slot.count-1],GL_QUERY_RESULT_AVAILABLE,&ready);
                if(!ready)continue;
                GLuint64 ns=0;
                for(int i=0;i<slot.count;i+=2){
                    GLuint64 a=0,b=0;
                    gl.GetQueryObjectui64v(slot.id[i],GL_QUERY_RESULT,&a);
                    gl.GetQueryObjectui64v(slot.id[i+1],GL_QUERY_RESULT,&b);
                    if(b>a)ns+=b-a;
                }
                if(slot.serial>latest){measured=double(ns)*.000001;latest=slot.serial;}
                slot.count=0;
            }
            if(!active)active=&slot;
        }
        if(active){
            active->serial=++serial;
            if(!active->id[0])gl.GenQueries(8,active->id);
        }
    }
    void mark(){if(active && active->count<8)stamp(active->id[active->count++],0x8E28);}
    void shutdown(){
        for(auto& slot:ring)if(slot.id[0])gl.DeleteQueries(8,slot.id);
        *this={};
    }
};
#else
struct Timer {double measured=-1;void poll(){} void mark(){} void shutdown(){}};
#endif
struct Sample {
    Timer* timer;
    explicit Sample(Timer* p):timer(p){if(timer)timer->mark();}
    ~Sample(){if(timer)timer->mark();}
};
}
