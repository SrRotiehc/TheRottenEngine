#pragma once
#include <chrono>
#include <thread>
#ifdef _WIN32
#include <windows.h>
#endif

namespace blue {
// One timer per calling thread. Never change the process-wide timer period.
// This code runs only under an explicit FPS cap, with Python's GIL released.
inline void waitForFrame(std::chrono::steady_clock::time_point deadline) {
    using Clock=std::chrono::steady_clock;
    using namespace std::chrono;
#if defined(_WIN32) && defined(CREATE_WAITABLE_TIMER_HIGH_RESOLUTION)
    struct Timer {
        HANDLE handle=CreateWaitableTimerExW(nullptr,nullptr,CREATE_WAITABLE_TIMER_HIGH_RESOLUTION,
                                              TIMER_MODIFY_STATE | SYNCHRONIZE);
        ~Timer() { if (handle) CloseHandle(handle); }
    };
    static thread_local Timer timer;
    if (timer.handle) {
        const auto left=deadline-Clock::now()-microseconds(150);
        if (left>microseconds(0)) {
            LARGE_INTEGER due;
            due.QuadPart=-duration_cast<duration<long long,std::ratio<1,10000000>>>(left).count();
            if (due.QuadPart<0 && SetWaitableTimer(timer.handle,&due,0,nullptr,nullptr,FALSE)) {
                if (WaitForSingleObject(timer.handle,INFINITE)==WAIT_OBJECT_0) {
                    while (Clock::now()<deadline) {}
                    return;
                }
            }
        }
    }
#endif
    std::this_thread::sleep_until(deadline-microseconds(500));
    while (Clock::now()<deadline) {}
}
} // namespace blue
