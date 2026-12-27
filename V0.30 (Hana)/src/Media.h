#pragma once
#include "MediaPipe.h"
#include <iomanip>

namespace media {
#ifdef _WIN32
constexpr int flags=0x08000000; // CREATE_NO_WINDOW
#else
constexpr int flags=0;
#endif
using Args=std::vector<std::string>;
std::string executable(const char* name) {
#ifdef __ANDROID__
    throw std::runtime_error("TRE Android does not yet have a native video decoder/encoder backend.");
#endif
    auto path=py::module_::import_("shutil").attr("which")(name);
    if (path.is_none()) throw std::runtime_error(std::string("TRE could not find ")+name+
        ". Install FFmpeg with ffprobe and add its bin folder to PATH.");
    return py::cast<std::string>(path);
}
std::string localFile(const std::string& path) {
    if (path.empty() || path.find('\0')!=std::string::npos ||
        !std::filesystem::is_regular_file(std::filesystem::u8path(path)))
        throw std::runtime_error("TRE expected a local media file. "+path);
    return std::filesystem::absolute(std::filesystem::u8path(path)).u8string();
}
std::string decimal(double n) {
    std::ostringstream s;
    s.imbue(std::locale::classic());
    s<<std::fixed<<std::setprecision(9)<<n;
    return s.str();
}
struct Process {
    py::object child;
#ifdef _WIN32
    py::object job;
#endif
    std::unique_ptr<blue::MediaPipe> pipe;
    Process(const Process&)=delete;
    Process()=default;
    void reset() noexcept {
        if (!child.is_valid()) return;
        if (pipe) pipe->cancel();
#ifdef _WIN32
        // A package manager may return a launcher rather than FFmpeg itself.
        // The shared owned job closes all descendants before joining readers.
        if (job.is_valid()) {
            try { job.attr("terminate")(); } catch (const py::python_error&) {}
            job=py::object();
        }
#endif
        try { child.attr("kill")(); } catch (const py::python_error&) {}
        pipe.reset();
        try {
            child.attr("stdout").attr("close")();
#ifdef _WIN32
            child.attr("wait")(py::arg("timeout")=2);
#else
            child.attr("wait")();
#endif
        } catch (const py::python_error&) {}
        child=py::object();
    }
    ~Process(){ reset(); }
    void open(Args args,int w,int h,bool alpha,blue::audio::Feed* audio=nullptr) {
        reset();
        auto sp=py::module_::import_("subprocess");
#ifdef _WIN32
        auto owned=py::borrow<py::tuple>(py::module_::import_("tre").attr("_spawn_media_process")(args,sp.attr("PIPE"),sp.attr("DEVNULL"),0));
        child=py::borrow<py::object>(owned[0]);
        job=py::borrow<py::object>(owned[1]);
#else
        child=sp.attr("Popen")(args,py::arg("stdin")=sp.attr("DEVNULL"),
            py::arg("stdout")=sp.attr("PIPE"),py::arg("stderr")=sp.attr("DEVNULL"),
            py::arg("bufsize")=0,py::arg("creationflags")=flags);
#endif
        auto fd=child.attr("stdout").attr("fileno")();
#ifdef _WIN32
        fd=py::module_::import_("msvcrt").attr("get_osfhandle")(fd);
#endif
        pipe=std::make_unique<blue::MediaPipe>(py::cast<std::intptr_t>(fd),w,h,alpha,audio);
        if (!pipe->first()) {
            reset();
            throw std::runtime_error(audio?"TRE FFmpeg could not decode audio. Try audio=False.":
                "TRE FFmpeg could not decode a frame. Check the codec and seek time.");
        }
    }
};
double rateOf(const std::string& s) {
    std::istringstream stream(s);
    stream.imbue(std::locale::classic());
    double a=0,b=1;
    stream>>a;
    if (stream.peek()=='/') { stream.get(); stream>>b; }
    return b>0?a/b:0;
}
struct Video;
std::unordered_set<Video*> videos;
struct Video:Canvas {
    Video(){ videos.insert(this); }
    std::string file,audioFile,decoder;
    std::vector<blue::Image> frames;
    double fps=0,length=0,position=0,base=0,gain=1,frameOffset=0;
    bool loops=false,alpha=true,active=false,paused=false,animatedImage=false;
    std::uint64_t index=0;
    using Clock=std::chrono::steady_clock;
    Clock::time_point epoch,pausedAt;
    std::unique_ptr<blue::audio::Feed> feed;
    Process video,sound;
    blue::Image staging;

    void probe(const std::string& path,bool audio) {
        file=localFile(path);
        auto sp=py::module_::import_("subprocess");
        Args cmd{executable("ffprobe"),"-v","error","-protocol_whitelist","file,pipe",
            "-show_entries","stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,duration:stream_tags=alpha_mode:format=duration",
            "-of","json",file};
#ifdef _WIN32
        auto raw=py::module_::import_("tre").attr("_media_command")(cmd,15,true);
#else
        auto r=sp.attr("run")(cmd,py::arg("stdout")=sp.attr("PIPE"),py::arg("stderr")=sp.attr("DEVNULL"),
            py::arg("stdin")=sp.attr("DEVNULL"),py::arg("timeout")=15,py::arg("creationflags")=flags);
        if (py::cast<int>(r.attr("returncode"))!=0) throw std::runtime_error("TRE cannot identify the video. "+path);
        py::object raw=r.attr("stdout");
#endif
        auto info=py::module_::import_("json").attr("loads")(raw);
        auto field=[](py::handle item,const char* key) {
            return py::cast<std::string>(py::str(item.attr("get")(key,"")));
        };
        for (auto stream:py::borrow<py::list>(info["streams"])) {
            auto type=field(stream,"codec_type");
            if (type=="audio" && audio) audioFile=file;
            if (type!="video" || width) continue;
            width=py::cast<int>(stream["width"]);
            height=py::cast<int>(stream["height"]);
            fps=rateOf(field(stream,"avg_frame_rate"));
            if (!(fps>0)) fps=rateOf(field(stream,"r_frame_rate"));
            length=rateOf(field(stream,"duration"));
            auto codec=field(stream,"codec_name");
            animatedImage=codec=="gif" || codec=="apng";
            if (animatedImage) fps=50;
            if (alpha && (codec=="vp9" || codec=="vp8")) {
                auto tags=stream.attr("get")("tags",py::dict());
                if (field(tags,"alpha_mode")=="1" || field(tags,"ALPHA_MODE")=="1")
                    decoder=codec=="vp9"?"libvpx-vp9":"libvpx";
            }
        }
        if (!(length>0)) length=rateOf(field(info["format"],"duration"));
        // Some APNG demuxers only expose per-packet durations. Count the
        // delays without expanding the animation into a list of RGBA frames.
        if (animatedImage && !(length>0)) {
            Args delays{cmd.front(),"-v","error","-protocol_whitelist","file,pipe",
                        "-select_streams","v:0","-show_entries","packet=duration_time",
                        "-of","csv=p=0",file};
#ifdef _WIN32
            auto delayBytes=py::module_::import_("tre").attr("_media_command")(delays,15,true);
#else
            auto scan=sp.attr("run")(delays,py::arg("stdin")=sp.attr("DEVNULL"),
                py::arg("stdout")=sp.attr("PIPE"),py::arg("stderr")=sp.attr("DEVNULL"),
                py::arg("timeout")=15,py::arg("creationflags")=flags);
            py::object delayBytes=scan.attr("stdout");
#endif
            std::istringstream rows(py::cast<std::string>(delayBytes.attr("decode")("ascii")));
            std::string line;
            while (std::getline(rows,line)) length+=rateOf(line);
        }
        if (width<1 || height<1 || width>8192 || height>8192 ||
            unsigned(std::max(width,height))>textureLimit())
            throw std::runtime_error("TRE video needs a visual track with dimensions in 1..8192.");
        if (!(length>0 && length<86400)) throw std::runtime_error("TRE needs a finite video duration under 24 hours.");
        fps=fps>0?std::min(fps,240.):30.;
    }
    Args command(bool audio,double from) const {
        Args args{executable("ffmpeg"),"-nostdin","-v","error","-protocol_whitelist","file,pipe",
                  "-filter_threads","1","-threads","2","-noautorotate"};
        if (loops) args.insert(args.end(),{"-stream_loop","-1"});
        if (!audio && !decoder.empty()) args.insert(args.end(),{"-c:v",decoder});
        // Animated image demuxers may drop the current frame on input seek.
        // For other formats decode just the last second before the target.
        double fast=animatedImage?0:std::max(0.,from-1.);
        if (fast>0) args.insert(args.end(),{"-ss",decimal(fast)});
        args.insert(args.end(),{"-i",audio?audioFile:file});
        if (from>fast) args.insert(args.end(),{"-ss",decimal(from-fast)});
        if (audio) args.insert(args.end(),{"-map","0:a:0","-vn","-ac","2","-ar","48000",
            "-af","aresample=48000:async=1:first_pts=0,apad","-f","f32le","pipe:1"});
        else args.insert(args.end(),{"-map","0:v:0","-an","-vf","fps="+decimal(fps),
            "-pix_fmt","rgba","-threads","1","-f","rawvideo","pipe:1"});
        return args;
    }
    void silence() {
        if (feed) blue::audio::disconnect(feed.get());
        sound.reset();
        feed.reset();
    }
    void startAudio() {
        if (audioFile.empty()) return;
        feed=std::make_unique<blue::audio::Feed>();
        feed->gain=float(gain);
        try {
            sound.open(command(true,base),0,0,false,feed.get());
            blue::audio::connect(feed.get());
            if(blue::audio::silentOutput)silence(); // Use the video clock.
        } catch (...) { silence(); throw; }
    }
    void loadFrame(double time) {
        if (file.empty()) {
            auto i=std::min(std::size_t(time*fps),frames.size()-1);
            publish(frames[i]);
            index=i;
        } else {
            double snapped=std::floor(time*fps+1e-7)/fps;
            frameOffset=time-snapped;
            video.open(command(false,snapped),width,height,alpha);
            video.pipe->take(staging,1);
            publish(staging);
            index=0;
        }
    }
    void seek(double time) {
        check();
        if (!(time>=0 && time<=length)) throw py::value_error("TRE seek() needs seconds in [0, duration].");
        bool resume=active,hold=paused;
        active=paused=false;
        silence();
        double start=std::min(time,std::max(0.,length-1./fps));
        base=position=time;
        // A missing file, codec or executable must leave playback stopped.
        // A later play() can reopen the same position once the file is restored.
        try { loadFrame(start); }
        catch (...) { video.reset(); throw; }
        if (time==length) { video.reset(); return; }
        if (resume || hold) {
            startAudio();
            epoch=pausedAt=Clock::now();
            active=resume;
            paused=hold;
            if (feed) feed->paused=hold;
        }
    }
    void play(bool loop,double volume) {
        check();
        setVolume(volume);
        bool changed=loops!=loop;
        loops=loop;
        bool restart=active || paused || position>=length;
        active=paused=false;
        silence();
        if (changed || restart || (!file.empty() && !video.pipe)) seek(restart?0:position);
        startAudio();
        epoch=Clock::now();
        active=true;
        if (feed) feed->paused=false;
    }
    void advance() override {
        if (!active) return;
        double elapsed=feed?double(feed->consumed.load())/96000.:
            std::chrono::duration<double>(Clock::now()-epoch).count();
        if (feed && sound.pipe->finished && feed->consumed.load()==feed->written.load())
            throw std::runtime_error("TRE FFmpeg audio stream ended unexpectedly.");
        auto t=base+elapsed;
        bool end=!loops && t>=length;
        position=loops?std::fmod(t,length):std::min(t,length);
        if (file.empty()) {
            auto i=std::min(std::size_t(position*fps),frames.size()-1);
            if (i!=index) { publish(frames[i]); index=i; }
        } else {
            if (!video.pipe || video.pipe->failed) {
                active=false;
                silence();
                video.reset();
                throw std::runtime_error("TRE video reader failed. Check the file and call play() to retry.");
            }
            auto desired=std::uint64_t((elapsed+frameOffset)*fps+1e-7);
            if (desired>index) {
                auto n=video.pipe->take(staging,std::size_t(desired-index));
                if (n) { publish(staging); index+=n; }
            }
        }
        if (end) { active=false; silence(); video.reset(); }
    }
    void pause() {
        check();
        if (!active) return;
        if (feed) feed->paused=true;
        advance();
        pausedAt=Clock::now();
        paused=active;
        active=false;
    }
    void resume() {
        check();
        if (!paused) return;
        if (feed) feed->paused=false;
        else epoch+=Clock::now()-pausedAt;
        active=true;
        paused=false;
    }
    void setVolume(double volume) {
        check();
        if (!(volume>=0 && volume<=1)) throw py::value_error("TRE video volume must be in [0,1].");
        gain=volume;
        if (feed) feed->gain=float(volume);
    }
    void stop() { check(); active=paused=loops=false; seek(0); }
    void unload() override {
        active=paused=false;
        silence();
        video.reset();
        frames.clear();
        staging={};
        Canvas::unload();
    }
    ~Video() override { videos.erase(this); unload(); }
};
void bind(py::module_& m) {
    py::class_<Video,Canvas>(m,"Video")
        .def("play",[](Video& v,bool loop,std::optional<double> volume){v.play(loop,volume.value_or(v.gain));},
             py::arg("loop")=false,py::arg("volume")=py::none())
        .def("stop",&Video::stop)
        .def("pause",&Video::pause)
        .def("resume",&Video::resume)
        .def("seek",&Video::seek,py::arg("seconds"))
        .def("volume",&Video::setVolume,py::arg("volume"))
        .def("volume",[](Video& v){return v.gain;})
        .def("time",[](Video& v){return v.position;})
        .def("duration",[](Video& v){return v.length;})
        .def("playing",[](Video& v){return v.active;})
        .def("paused",[](Video& v){return v.paused;})
        .def("looping",[](Video& v){return v.loops;})
        .def("hasAudio",[](Video& v){return !v.audioFile.empty();})
        .def("fps",[](Video& v){return v.fps;});
    auto openFile=[](const std::string& path,bool alpha,bool audio,const std::string& sound){
        requireGL();
        auto v=std::make_shared<Video>();
        v->alpha=alpha;
        v->probe(path,audio);
        if (audio && !sound.empty()) v->audioFile=localFile(sound);
        v->loadFrame(0);
        return v;
    };
    m.def("loadVideo",openFile,py::arg("path"),py::arg("alpha")=true,
          py::arg("audio")=true,py::arg("sound")="");
    m.def("loadAnimation",openFile,py::arg("path"),py::arg("alpha")=true,
          py::arg("audio")=true,py::arg("sound")="");
    m.def("loadAnimation",[](const Args& files,double fps,const std::string& sound,bool alpha){
        requireGL();
        if (files.empty() || !(fps>0 && fps<=240))
            throw py::value_error("TRE loadAnimation() needs image paths and a frame rate in (0,240].");
        auto v=std::make_shared<Video>();
        v->alpha=alpha;
        v->fps=fps;
        v->length=files.size()/fps;
        auto limit=textureLimit();
        std::size_t total=0;
        for (const auto& f:files) {
            auto img=blue::loadImage(localFile(f),limit);
            total+=img.rgba.size();
            if (total>256u*1024*1024) throw py::value_error("TRE image sequence exceeds 256 MiB. Use loadVideo().");
            if (!v->frames.empty() && (img.width!=v->frames[0].width || img.height!=v->frames[0].height))
                throw py::value_error("TRE animation frames must have identical dimensions.");
            if (!alpha) for (std::size_t i=3;i<img.rgba.size();i+=4) img.rgba[i]=255;
            v->frames.push_back(std::move(img));
        }
        if (!sound.empty()) v->audioFile=localFile(sound);
        v->loadFrame(0);
        return v;
    },py::arg("frames"),py::arg("fps")=12.,py::arg("sound")="",py::arg("alpha")=true);
}
} // namespace media
