#pragma once
#include "Audio.h"
#include "Assets.h"
#include <condition_variable>
#include <deque>
#include <thread>
#include <mutex>
#include <atomic>

namespace blue {
// Python owns the subprocess and descriptor. Only this thread reads the
// descriptor. No Python or GL calls on the worker or mixer threads.
struct MediaPipe {
    std::intptr_t descriptor;
    int width,height;
    bool alpha;
    audio::Feed* feed;
    std::atomic<bool> stop{false},finished{false},failed{false};
    std::mutex mutex;
    std::condition_variable ready;
    std::deque<Image> queue;
    std::vector<Image> recycled;
    std::thread worker;
    MediaPipe(std::intptr_t fd,int w,int h,bool a,audio::Feed* audio)
        :descriptor(fd),width(w),height(h),alpha(a),feed(audio),worker(&MediaPipe::run,this) {}
    ~MediaPipe() { cancel(); if (worker.joinable()) worker.join(); }
    void cancel() { std::lock_guard<std::mutex> lock(mutex); stop=true; ready.notify_all(); }
    bool first();
    std::size_t take(Image& result,std::size_t count);
private:
    std::size_t readBytes(void* dest,std::size_t count);
    void run() noexcept;
};
} // namespace blue
