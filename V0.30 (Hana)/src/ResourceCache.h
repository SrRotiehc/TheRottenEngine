#pragma once
#include <mutex>
#include <list>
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
// CPU loaders may run concurrently. GL-backed caches are graphics-thread only.
std::atomic<uint64_t> evictions{0};
template<class T> struct Cache {
    using Order=std::list<std::string>;
    struct Entry {
        std::shared_ptr<T> object;
        size_t bytes;
        Order::iterator position;
    };
    std::mutex mutex;
    Order order;
    std::unordered_map<std::string,Entry> entries;
    size_t used=0,budget=64*1024*1024,limit=1024;
    std::uint64_t generation=0;
    void clear(){
        std::lock_guard<std::mutex> lock(mutex);
        entries.clear();order.clear();used=0;++generation;
    }
    void trim(size_t incoming,size_t extra){
        while(!order.empty() && (used>budget-incoming || entries.size()+extra>limit)){
            auto i=entries.find(order.back());
            used-=i->second.bytes;
            entries.erase(i);
            order.pop_back();
            ++evictions;
        }
    }
    void configure(size_t mb,size_t count){
        std::lock_guard<std::mutex> lock(mutex);
        budget=mb*1048576;limit=count;
        trim(0,0);
    }
    size_t usage(){
        std::lock_guard<std::mutex> lock(mutex);
        return used;
    }
    std::shared_ptr<T> lookup(const std::string& name){
        auto i=entries.find(name);
        if(i==entries.end())return {};
        order.splice(order.begin(),order,i->second.position);
        return i->second.object;
    }
    template<class Loader,class Weight>
    std::shared_ptr<T> fetch(const std::string& name,Loader load,Weight weight){
        std::uint64_t stamp;
        {
            std::lock_guard<std::mutex> lock(mutex);
            if(auto item=lookup(name)){++hits;return item;}
            stamp=generation;
        }
        ++misses;
        auto result=load();
        size_t bytes=weight(*result);
        std::lock_guard<std::mutex> lock(mutex);
        if(bytes>budget || !limit || stamp!=generation)return result;
        if(auto item=lookup(name))return item;
        trim(bytes,1);
        order.push_front(name);
        try{ entries.emplace(name,Entry{result,bytes,order.begin()}); }
        catch(...){order.pop_front();throw;}
        used+=bytes;
        return result;
    }
    template<class Loader,class Weight>
    std::shared_ptr<T> get(const std::string& path,int variant,Loader load,Weight weight){
        if(path.empty() || path.find('\0')!=std::string::npos)return load();
        return fetch(key(path,variant),load,weight);
    }
};
Cache<Mesh> spheres;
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
