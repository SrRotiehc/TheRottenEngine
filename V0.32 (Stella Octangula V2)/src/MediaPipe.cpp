#include "MediaPipe.h"
#include <algorithm>
#include <chrono>
#ifdef _WIN32
#include <windows.h>
#else
#include <cerrno>
#include <unistd.h>
#endif

namespace blue {
std::size_t MediaPipe::readBytes(void* dest,std::size_t count) {
    auto* out=static_cast<unsigned char*>(dest);
    std::size_t done=0;
    while (!stop && done<count) {
#ifdef _WIN32
        DWORD n=0;
        if (!ReadFile(reinterpret_cast<HANDLE>(descriptor),out+done,DWORD(count-done),&n,nullptr)) break;
#else
        auto n=::read(int(descriptor),out+done,count-done);
        if (n<0 && errno==EINTR) continue;
#endif
        if (n<=0) break;
        done+=std::size_t(n);
    }
    return done;
}
void MediaPipe::run() noexcept {
    try {
        if (feed) {
            while (!stop) {
                auto pos=feed->written.load(std::memory_order_relaxed);
                auto space=feed->data.size()-(pos-feed->consumed.load(std::memory_order_acquire));
                if (space<2048) { std::this_thread::sleep_for(std::chrono::milliseconds(3)); continue; }
                auto idx=pos%feed->data.size();
                auto count=std::min<std::size_t>(2048,feed->data.size()-idx);
                auto bytes=readBytes(feed->data.data()+idx,count*sizeof(float));
                if (!bytes) break;
                feed->written.store(pos+bytes/8*2,std::memory_order_release);
                if (!pos) { std::lock_guard<std::mutex> lock(mutex); ready.notify_all(); }
                if (bytes<count*sizeof(float)) break;
            }
        } else {
            std::size_t limit=width*std::size_t(height)>4000000?2:4;
            while (!stop) {
                std::unique_lock<std::mutex> lock(mutex);
                ready.wait(lock,[&](){return stop || queue.size()<limit;});
                if (stop) break;
                Image frame;
                if (!recycled.empty()) {
                    frame=std::move(recycled.back());
                    recycled.pop_back();
                }
                lock.unlock();
                if (frame.rgba.empty()) frame.allocate(width,height,8192);
                if (readBytes(frame.rgba.data(),frame.rgba.size())!=frame.rgba.size()) break;
                if (!alpha) for (std::size_t i=3;i<frame.rgba.size();i+=4) frame.rgba[i]=255;
                lock.lock();
                queue.push_back(std::move(frame));
                lock.unlock();
                ready.notify_all();
            }
        }
    } catch (...) { failed=true; }
    std::lock_guard<std::mutex> lock(mutex);
    finished=true;
    ready.notify_all();
}
bool MediaPipe::first() {
    std::unique_lock<std::mutex> lock(mutex);
    ready.wait_for(lock,std::chrono::seconds(15),[&](){
        return finished || (feed?feed->written.load()!=0:!queue.empty());
    });
    return feed?feed->written.load()!=0:!queue.empty();
}
std::size_t MediaPipe::take(Image& result,std::size_t count) {
    std::unique_lock<std::mutex> lock(mutex);
    auto n=std::min(count,queue.size());
    if (n) {
        // Return the last uploaded buffer and any skipped frames to the
        // reader. No large allocation or zero fill in steady playback.
        if (!result.rgba.empty()) recycled.push_back(std::move(result));
        for (std::size_t i=1;i<n;++i) {
            recycled.push_back(std::move(queue.front()));
            queue.pop_front();
        }
        result=std::move(queue.front());
        queue.pop_front();
        lock.unlock();
        ready.notify_one();
    }
    return n;
}
} // namespace blue
