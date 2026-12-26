#pragma once
#include <mutex>
#include <filesystem>
#include <thread>
#include <atomic>
#include <cstdint>

namespace resources {
std::atomic<uint64_t> hits{0},misses{0};
std::thread::id graphics;
template<class T> std::string stampKey(T stamp){
    // libc++ may use a 128-bit file clock; std::to_string has no such
    // overload. Preserve all timestamp bits instead of rounding to ms.
    if constexpr(sizeof(T)>8)
        return std::to_string(static_cast<std::int64_t>(stamp>>64))+"."+
               std::to_string(static_cast<std::uint64_t>(stamp));
    else
        return std::to_string(static_cast<std::int64_t>(stamp));
}
std::string key(const std::string& path,int variant){
    namespace fs=std::filesystem;
    auto file=fs::absolute(fs::u8path(path));
    std::error_code ec;
    auto time=fs::last_write_time(file,ec).time_since_epoch();
#ifdef TRE_WEB_EXPERIMENT
    auto stamp=std::chrono::duration_cast<std::chrono::milliseconds>(time).count();
#else
    auto stamp=time.count();
#endif
    return file.lexically_normal().u8string()+"\n"+stampKey(stamp)+"\n"+std::to_string(variant);
}
// Only immutable CPU data crosses threads. Decoders run outside the lock.
template<class T> struct Cache {
    std::mutex mutex;
    std::unordered_map<std::string,std::shared_ptr<T>> entries;
    size_t used=0;
    void clear(){
        std::lock_guard<std::mutex> lock(mutex);
        entries.clear();used=0;
    }
    template<class Loader,class Weight>
    std::shared_ptr<T> get(const std::string& path,int variant,Loader load,Weight weight){
        if(path.empty() || path.find('\0')!=std::string::npos)return load();
        auto name=key(path,variant);
        {
            std::lock_guard<std::mutex> lock(mutex);
            auto i=entries.find(name);
            if(i!=entries.end()){++hits;return i->second;}
        }
        ++misses;
        auto result=load();
        size_t bytes=weight(*result);
        constexpr size_t budget=64*1024*1024;
        if(bytes>budget)return result;
        std::lock_guard<std::mutex> lock(mutex);
        if(used+bytes>budget || entries.size()>=128){entries.clear();used=0;}
        auto added=entries.emplace(name,result);
        if(added.second)used+=bytes;
        return added.first->second;
    }
};
Cache<blue::Image> images;
Cache<blue::MeshData> models;
Cache<blue::audio::Sound> sounds;
auto image(const std::string& path,unsigned limit){
    return images.get(path,int(limit),[&]{return std::make_shared<blue::Image>(blue::loadImage(path,limit));},
        [](const auto& data){return data.rgba.size();});
}
auto mesh(const std::string& path,bool materials){
    return models.get(path,materials,[&]{return std::make_shared<blue::MeshData>(blue::loadMesh(path,materials));},
        [](const auto& data){
            size_t size=4*(data.vertices.size()+data.indices.size())+12*data.normals.size();
            for(auto& s:data.surfaces)
                for(auto t:{s.texture,s.normalMap})if(t)size+=t->encoded.size()+t->raw.rgba.size();
            return size;
        });
}
auto sound(const std::string& path){
    return *sounds.get(path,0,[&]{return std::make_shared<blue::audio::Sound>(blue::audio::loadSound(path));},
        [](const auto& data){return data.clip->samples.size()*sizeof(float);});
}
} // resources
