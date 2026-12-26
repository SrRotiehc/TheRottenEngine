#pragma once
// Query availability before reading. Never wait on the GPU for profiling.
namespace metrics {
std::unordered_map<GLuint,size_t> bytes;
std::unordered_set<GLuint> liveQueries,liveBuffers;
struct Clock {
    struct Slot { GLuint id=0; bool pending=false; };
    Slot ring[4];
    Slot* active=nullptr;
    double gpuMs=0;
    std::chrono::steady_clock::time_point start;
    void begin(){
        if(active)return;
        start=std::chrono::steady_clock::now();
#ifdef TRE_WEB_EXPERIMENT
        gpuMs=-1;return;
#endif
        if (!glCaps.timerBits) return; // CPU timing remains available
        for(auto& slot:ring){
            if(slot.pending){
                GLuint ready=0;
                gl.GetQueryObjectuiv(slot.id,GL_QUERY_RESULT_AVAILABLE,&ready);
                if(!ready)continue;
                GLuint64 ns=0;
                gl.GetQueryObjectui64v(slot.id,GL_QUERY_RESULT,&ns);
                gpuMs=double(ns)*.000001;
                slot.pending=false;
            }
            if(!active)active=&slot;
        }
        if(active){
            if(!active->id)gl.GenQueries(1,&active->id);
            gl.BeginQuery(GL_TIME_ELAPSED,active->id);
        }
    }
    void finish(){
        if(active){
            gl.EndQuery(GL_TIME_ELAPSED);
            active->pending=true;
            active=nullptr;
        }
        stats.cpuMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
        stats.gpuMs=gpuMs;
    }
    void shutdown(){
        if(active)finish();
        for(auto& s:ring)if(s.id)gl.DeleteQueries(1,&s.id);
        for(auto id:liveQueries)gl.DeleteQueries(1,&id);
        for(auto id:liveBuffers)gl.DeleteBuffers(1,&id);
        liveQueries.clear(); liveBuffers.clear(); bytes.clear();
        *this={};
    }
} clock;
std::uint64_t epoch=0;
struct Occlusion {
    GLuint id=0;
    bool pending=false;
    std::uint64_t generation=epoch;
    unsigned skip=0;
    std::array<float,16> last{};
    bool visible(const std::array<float,16>& clip){
        if(pending){
            GLuint ready=0;
            gl.GetQueryObjectuiv(id,GL_QUERY_RESULT_AVAILABLE,&ready);
            if(ready){
                GLuint shown=1;
                gl.GetQueryObjectuiv(id,GL_QUERY_RESULT,&shown);
                pending=false;
                skip=shown?0:2;
            }
        }
        if(last!=clip)skip=0;
        if(!skip)return true;
        --skip;
        return false;
    }
    bool begin(const std::array<float,16>& clip){
        if(!glCaps.occlusionBits || pending)return false;
        if(!id){gl.GenQueries(1,&id);liveQueries.insert(id);}
        gl.BeginQuery(GL_ANY_SAMPLES_PASSED,id);
        pending=true;last=clip;
        return true;
    }
    ~Occlusion(){if(generation==epoch && liveQueries.erase(id))gl.DeleteQueries(1,&id);}
};
struct Stream {
    GLuint id=0;
    GLsizei count=0;
    std::uint64_t revision=++nextRevision,generation=epoch;
    phys::Bounds bounds;
    ~Stream(){if(generation==epoch && liveBuffers.erase(id))gl.DeleteBuffers(1,&id);}
};
}
void releaseTextures(GLsizei n,const GLuint* ids){
    for(int i=0;i<n;++i)metrics::bytes.erase(ids[i]);
    glDeleteTextures(n,ids);
}
