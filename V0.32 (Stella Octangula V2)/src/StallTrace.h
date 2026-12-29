#pragma once
#include <array>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <ctime>
#ifdef _WIN32
#include <windows.h>
#endif

namespace blue {
// Opt in with TRE_TRACE_STALLS=1 before start(). Measure the host thread,
// never force a GPU synchronization. Only report after the game loop ends.
struct StallTrace {
    using Clock=std::chrono::steady_clock;
    using Millis=std::chrono::duration<double,std::milli>;
    enum Stage { Clear, Scene, Hud, Audio, Present, Flush, Swap, Limit, Events, Simulation, Count };
    struct Sample {
        std::array<double,Count> ms{};
        double total=0, cpu=0, elapsed=0;
        std::uint64_t frame=0, pixels=0;
    };
    static constexpr unsigned capacity=16;
    static constexpr double threshold=150;
    bool enabled=false;
    Sample current{}, worst{}, last{};
    std::array<Sample,capacity> ring{};
    Clock::time_point started{}, previous{};
    double previousCpu=0, first=0, elapsedMs=0, simulationSeconds=0;
    std::uint64_t frames=0, pauses=0;

    static double threadMs() {
#ifdef _WIN32
        FILETIME created, exited, kernel, user;
        if (!GetThreadTimes(GetCurrentThread(),&created,&exited,&kernel,&user)) return 0;
        auto ticks=[](FILETIME t) { return (std::uint64_t(t.dwHighDateTime)<<32) | t.dwLowDateTime; };
        return double(ticks(kernel)+ticks(user))/10000;
#else
        timespec ts{};
        clock_gettime(CLOCK_THREAD_CPUTIME_ID,&ts);
        return double(ts.tv_sec)*1000+double(ts.tv_nsec)/1e6;
#endif
    }
    struct Timer {
        StallTrace& trace;
        Stage stage;
        Clock::time_point then;
        Timer(StallTrace& t, Stage s):trace(t),stage(s) {
            if (trace.enabled) then=Clock::now();
        }
        ~Timer() {
            if (trace.enabled) trace.current.ms[stage]+=Millis(Clock::now()-then).count();
        }
    };
    void start() {
        *this={};
        const char* flag=std::getenv("TRE_TRACE_STALLS");
        enabled=flag && flag[0]=='1' && flag[1]=='\0';
        if (!enabled) return;
        previousCpu=threadMs();
        started=previous=Clock::now();
    }
    void finishFrame(std::uint64_t pixels, double delta) {
        if (!enabled) return;
        auto now=Clock::now();
        double cpu=threadMs();
        current.frame=++frames;
        current.total=Millis(now-previous).count();
        current.elapsed=Millis(now-started).count()/1000;
        current.cpu=cpu-previousCpu;
        current.pixels=pixels;
        // Keep asset loading and first-use shader work separate.
        if (frames==1) first=current.total;
        else {
            elapsedMs+=current.total;
            simulationSeconds+=delta;
            if (current.total>worst.total) worst=current;
            if (current.total>=threshold) ring[pauses++%capacity]=current;
        }
        last=current;
        previous=now;
        previousCpu=cpu;
        current={};
    }
    static void print(const Sample& s) {
        static constexpr const char* names[]={"clear","scene","hud","audio","present","flush",
                                             "swap","limit","events","simulation"};
        double other=s.total;
        std::fprintf(stderr,"TRE frame=%llu t=%.3fs total=%.2f cpu=%.2f",
                     (unsigned long long)s.frame,s.elapsed,s.total,s.cpu);
        for (unsigned i=0;i<Count;++i) {
            other-=s.ms[i];
            std::fprintf(stderr," %s=%.2f",names[i],s.ms[i]);
        }
        std::fprintf(stderr," other=%.2f shadowPixels=%llu\n",other,(unsigned long long)s.pixels);
    }
    void report(const char* backend) {
        if (!enabled) return;
        enabled=false;
        std::fprintf(stderr,"TRE trace (ms) video=%s frames=%llu first=%.2f maxAfterFirst=%.2f pauses>=%.0fms=%llu\n",
                     backend?backend:"unknown",(unsigned long long)frames,first,worst.total,
                     threshold,(unsigned long long)pauses);
        if (elapsedMs>0)
            std::fprintf(stderr,"TRE after first frame wall=%.3fs simulation=%.3fs avgFPS=%.2f\n",
                         elapsedMs/1000,simulationSeconds,1000.*(frames-1)/elapsedMs);
        const auto begin=pauses>capacity?pauses-capacity:0;
        if (worst.frame && (!pauses || worst.frame<ring[begin%capacity].frame)) print(worst);
        for (auto i=begin;i<pauses;++i) print(ring[i%capacity]);
    }
};
} // namespace blue
