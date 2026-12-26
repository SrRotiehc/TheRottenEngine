#pragma once
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <limits>
#include <stdexcept>
#include <vector>

namespace blue::audioInput {
// Single capture writer, single reader; caller synchronizes with SDL's
// device lock. Preallocated storage, no allocation or blocking in callback.
class Ring {
    std::vector<std::uint8_t> data;
    const std::size_t block,capacityFrames;
    std::size_t begin=0,count=0;
    std::uint64_t lost=0;
    static std::size_t bytes(std::size_t frames,std::size_t frameBytes){
        if(!frames||!frameBytes||frames>64*1024*1024/frameBytes)
            throw std::invalid_argument("TRE audio input buffer exceeds 64 MiB.");
        return frames*frameBytes;
    }
public:
    Ring(std::size_t frames,std::size_t frameBytes)
        :data(bytes(frames,frameBytes)),block(frameBytes),capacityFrames(frames){}
    std::size_t available()const{return count;}
    std::size_t capacity()const{return capacityFrames;}
    std::uint64_t dropped()const{return lost;}
    void clear(){begin=count=0;lost=0;}
    void release(){clear();std::vector<std::uint8_t>().swap(data);}
    void write(const std::uint8_t* src,std::size_t byteCount)noexcept{
        std::size_t offered=byteCount/block;
        std::size_t keep=std::min(offered,capacityFrames-count);
        std::size_t drop=offered-keep;
        lost+=std::min<std::uint64_t>(drop,std::numeric_limits<std::uint64_t>::max()-lost);
        if(!keep)return;
        const auto end=(begin+count)%capacityFrames;
        const auto first=std::min(keep,capacityFrames-end);
        std::memcpy(data.data()+end*block,src,first*block);
        if(keep>first)std::memcpy(data.data(),src+first*block,(keep-first)*block);
        count+=keep;
    }
    std::size_t read(std::uint8_t* dst,std::size_t frames)noexcept{
        frames=std::min(frames,count);
        if(!frames)return 0;
        const auto first=std::min(frames,capacityFrames-begin);
        std::memcpy(dst,data.data()+begin*block,first*block);
        if(frames>first)std::memcpy(dst+first*block,data.data(),(frames-first)*block);
        begin=(begin+frames)%capacityFrames;
        count-=frames;
        return frames;
    }
};
}
