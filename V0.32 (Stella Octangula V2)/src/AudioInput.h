#pragma once
#include "AudioInputRing.h"
#include <SDL2/SDL.h>
#include <cmath>
#include <memory>
#include <optional>
#include <string>
#include <tuple>
#include <stdexcept>

namespace blue::audioInput {
inline bool initialized=false;
inline void ensure(){
    if(initialized)return;
    // SDL audio subsystem is reference counted; playback has an independent
    // init/quit reference and remains active if an input is released.
    if(SDL_InitSubSystem(SDL_INIT_AUDIO)!=0)
        throw std::runtime_error(std::string("TRE audio input initialization failed: ")+SDL_GetError());
    initialized=true;
}
inline std::vector<std::string> devices(){
    ensure();
    const int count=SDL_GetNumAudioDevices(SDL_TRUE);
    std::vector<std::string> names;
    for(int i=0;i<count;++i)
        if(const char* name=SDL_GetAudioDeviceName(i,SDL_TRUE))names.emplace_back(name);
    return names;
}

class Input {
    SDL_AudioDeviceID device=0;
    const int rate,channels,width;
    Ring ring;
    struct Lock {
        SDL_AudioDeviceID id;
        explicit Lock(SDL_AudioDeviceID d):id(d){SDL_LockAudioDevice(id);}
        ~Lock(){SDL_UnlockAudioDevice(id);}
        Lock(const Lock&)=delete;
    };
    static std::size_t capacity(int rate,int chans,int width,double seconds){
        if(rate<8000||rate>192000||(chans!=1&&chans!=2)||(width!=1&&width!=2&&width!=4)||
           !std::isfinite(seconds)||seconds<.05||seconds>30)
            throw std::invalid_argument("TRE audio input requires 8000..192000 Hz, mono/stereo, 1/2/4 sample bytes and .05..30 buffer seconds.");
        return std::size_t(std::ceil(rate*seconds));
    }
    static void SDLCALL capture(void* context,Uint8* buffer,int len) noexcept{
        if(len>0)static_cast<Input*>(context)->ring.write(buffer,std::size_t(len));
    }
    void check()const{
        if(!device)throw std::runtime_error("TRE audio input is closed.");
    }
public:
    Input(const std::optional<std::string>& name,int r,int c,int w,double seconds)
        :rate(r),channels(c),width(w),ring(capacity(r,c,w,seconds),std::size_t(c)*w){
        if(name&& (name->empty()||name->find('\0')!=std::string::npos))
            throw std::invalid_argument("TRE audio input device requires an enumerated device name or None.");
        ensure();
        SDL_AudioSpec desired{},actual{};
        desired.freq=rate;
        desired.channels=Uint8(channels);
        desired.format=width==1?AUDIO_U8:width==2?AUDIO_S16LSB:AUDIO_S32LSB;
        desired.samples=256;
        desired.callback=capture;
        desired.userdata=this;
        // SDL opens paused. Exact PCM format, no implicit negotiation exposed
        // to caller; SDL may convert internally to the device-native format.
        device=SDL_OpenAudioDevice(name?name->c_str():nullptr,SDL_TRUE,&desired,&actual,0);
        if(!device)throw std::runtime_error(std::string("TRE could not open audio input: ")+SDL_GetError());
        if(actual.freq!=rate||actual.channels!=channels||actual.format!=desired.format){
            close();
            throw std::runtime_error("TRE audio input did not provide the requested PCM format.");
        }
    }
    Input(const Input&)=delete;
    ~Input(){close();}
    bool isOpen()const{return device!=0;}
    bool running()const{return device&&SDL_GetAudioDeviceStatus(device)==SDL_AUDIO_PLAYING;}
    auto format()const{return std::make_tuple(rate,channels,width);}
    void clear(){
        check();Lock lock(device);ring.clear();
    }
    void start(bool reset){
        check();
        if(SDL_GetAudioDeviceStatus(device)==SDL_AUDIO_STOPPED)
            throw std::runtime_error("TRE audio input device stopped or disconnected.");
        if(reset)clear();
        SDL_PauseAudioDevice(device,0);
    }
    void stop(){
        check();SDL_PauseAudioDevice(device,1);
    }
    std::size_t available(){
        check();Lock lock(device);return ring.available();
    }
    std::uint64_t dropped(){
        check();Lock lock(device);return ring.dropped();
    }
    py::bytes read(std::optional<std::int64_t> maxFrames){
        check();
        if(maxFrames&&*maxFrames<0)
            throw std::invalid_argument("TRE audio input read frame count must be nonnegative.");
        std::size_t frames=available();
        if(maxFrames)frames=std::size_t(std::min<std::uint64_t>(frames,*maxFrames));
        const auto bytes=std::size_t(channels)*width;
        // Allocate before taking the device lock; the writer can only add
        // frames (drop-new overflow), and game-thread calls are serialized.
        std::vector<std::uint8_t> result(frames*bytes);
        {
            Lock lock(device);
            frames=ring.read(result.data(),frames);
        }
        return py::bytes(result.empty()?"":reinterpret_cast<const char*>(result.data()),frames*bytes);
    }
    void close(){
        if(!device)return;
        SDL_CloseAudioDevice(device); // waits for capture callback completion
        device=0;
        ring.release();
    }
};

inline std::vector<std::weak_ptr<Input>> inputs;
inline std::shared_ptr<Input> open(const std::optional<std::string>& name,int rate,int channels,int width,double seconds){
    inputs.erase(std::remove_if(inputs.begin(),inputs.end(),[](const auto& weak){
        auto p=weak.lock();return !p||!p->isOpen();
    }),inputs.end());
    if(inputs.size()>=8)throw std::runtime_error("TRE supports at most eight simultaneous audio input handles.");
    auto p=std::make_shared<Input>(name,rate,channels,width,seconds);
    inputs.push_back(p);
    return p;
}
inline void shutdown(){
    for(auto& weak:inputs)if(auto p=weak.lock())p->close();
    inputs.clear();
    if(initialized){SDL_QuitSubSystem(SDL_INIT_AUDIO);initialized=false;}
}
inline void bind(py::module_& m){
    py::class_<Input>(m,"AudioInput")
        .def("start",&Input::start,py::arg("clear")=true)
        .def("stop",&Input::stop)
        .def("running",&Input::running)
        .def("format",&Input::format)
        .def("available",&Input::available)
        .def("dropped",&Input::dropped)
        .def("read",&Input::read,py::arg("maxFrames").none()=py::none())
        .def("clear",&Input::clear)
        .def("close",&Input::close);
    m.def("audioInputDevices",&devices);
    m.def("openAudioInput",&open,py::arg("device").none()=py::none(),
          py::kw_only(),py::arg("sampleRate")=44100,py::arg("channels")=1,
          py::arg("sampleWidth")=2,py::arg("bufferSeconds")=5.);
}
}
