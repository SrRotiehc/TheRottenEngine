#pragma once
// Immutable uploads are shared independently of the lifetime of each handle.
// Do not release GL objects on a decoder thread.
struct UploadedImage {
    std::shared_ptr<LiveFrame> image;
    int width,height;
};
resources::Cache<UploadedImage> textureCache;

void checkTextureThread(){
    requireGL();
    if(resources::graphics!=std::this_thread::get_id())
        throw std::runtime_error("TRE use the graphics thread to update textures.");
}

std::shared_ptr<Canvas> cachedTexture(const std::string& path){
    checkTextureThread();
    if(path.empty() || path.find('\0')!=std::string::npos)
        throw py::value_error("TRE loadTexture() requires a nonempty image path.");
    unsigned limit=textureLimit();
    auto data=textureCache.get(path,int(limit),[&]{
        auto pixels=resources::image(path,limit);
        auto upload=std::make_shared<UploadedImage>();
        upload->image=std::make_shared<LiveFrame>();
        upload->image->id=uploadImage(*pixels,GL_CLAMP_TO_EDGE,path);
        upload->image->revision=++nextRevision;
        upload->width=pixels->width;
        upload->height=pixels->height;
        return upload;
    },[](const UploadedImage& img){return size_t(img.width)*img.height*4;});
    auto source=std::make_shared<Canvas>();
    source->image=data->image;
    source->width=data->width;
    source->height=data->height;
    return source;
}

std::shared_ptr<Canvas> textureSource(py::handle input,bool allowEmpty){
    checkTextureThread();
    if(auto src=liveSource(input))return src;
    auto path=argument<std::string>(input,"texture()","a path or a TextureSource");
    if(allowEmpty && path.empty())return {};
    return cachedTexture(path);
}

using Region=std::array<float,4>;
Region composeUV(const Region& sub,const Region& base){
    return {base[0]+sub[0]*base[2],base[1]+sub[1]*base[3],sub[2]*base[2],sub[3]*base[3]};
}

struct SpriteAnimation: Canvas {
    std::vector<int> frames;
    int columns,margin,spacing,atlasWidth,atlasHeight;
    size_t index=0;
    double rate,phase=0;
    bool loop,running,manual=false;

    void select(size_t i){
        index=i;
        int tile=frames[i];
        rect={float(margin+(tile%columns)*(width+spacing))/atlasWidth,
              float(margin+(tile/columns)*(height+spacing))/atlasHeight,
              float(width)/atlasWidth,float(height)/atlasHeight};
    }
    void seek(int tile){
        check();
        auto i=std::find(frames.begin(),frames.end(),tile);
        if(i==frames.end())throw py::value_error("TRE frame is not in this animation.");
        phase=0; select(size_t(i-frames.begin()));
    }
    void speed(double fps){
        check();
        if(!(fps>0 && std::isfinite(fps)))throw py::value_error("TRE fps must be positive and finite.");
        rate=fps;
    }
    void step(double dt){
        check();
        double delta=dt*rate;
        if(!(dt>=0 && std::isfinite(delta)))throw py::value_error("TRE invalid animation step.");
        if(!running)return;
        double cursor=index+phase+delta;
        if(cursor>=frames.size()){
            if(!loop){
                running=false; phase=0; select(frames.size()-1); return;
            }
            cursor=std::fmod(cursor,double(frames.size()));
        }
        size_t next=size_t(cursor);
        phase=cursor-next;
        if(index!=next)select(next);
    }
};
std::vector<std::weak_ptr<SpriteAnimation>> clips2D;
void advanceSprites(double seconds){
    auto keep=clips2D.begin();
    for(auto it=clips2D.begin();it!=clips2D.end();++it){
        auto clip=it->lock();
        if(!clip || clip->closed)continue;
        *keep++=*it;
        if(!clip->manual && seconds>0 && clip->running)clip->step(seconds);
        clip->manual=false;
    }
    clips2D.erase(keep,clips2D.end());
}

void bindTextures(py::module_& m){
    m.def("loadTexture",&cachedTexture,py::arg("path"));
    py::class_<SpriteAnimation,Canvas>(m,"SpriteAnimation")
        .def("frame",[](SpriteAnimation& a){a.check();return a.frames[a.index];})
        .def("frame",&SpriteAnimation::seek,py::arg("index"))
        .def("fps",[](SpriteAnimation& a){a.check();return a.rate;})
        .def("fps",&SpriteAnimation::speed,py::arg("value"))
        .def("playing",[](SpriteAnimation& a){return !a.closed && a.running;})
        .def("play",[](SpriteAnimation& a,std::optional<bool> loop){
            a.check();a.select(0);a.phase=0;a.running=true;if(loop)a.loop=*loop;
        },py::arg("loop")=py::none())
        .def("pause",[](SpriteAnimation& a){a.check();a.running=false;})
        .def("resume",[](SpriteAnimation& a){a.check();a.running=true;})
        .def("stop",[](SpriteAnimation& a){a.check();a.running=false;a.select(0);a.phase=0;})
        .def("update",[](SpriteAnimation& a,double dt){a.step(dt);a.manual=true;},py::arg("dt"));
    m.def("_sheetAnimation",[](const std::shared_ptr<Canvas>& source,int cols,int rows,int margin,
                               int spacing,std::vector<int> frames,double fps,bool loop,bool autoplay){
        checkTextureThread();
        if(!source)throw py::value_error("TRE sprite sheet requires a texture.");
        source->check();
        auto a=std::make_shared<SpriteAnimation>();
        auto dimension=[&](int size,int count){
            long long inner=size-2LL*margin-(count-1LL)*spacing;
            if(margin<0 || spacing<0 || count<1 || inner<count || inner%count)
                throw py::value_error("TRE sprite sheet dimensions must fit the grid exactly.");
            return int(inner/count);
        };
        a->width=dimension(source->width,cols);
        a->height=dimension(source->height,rows);
        if(frames.empty() || std::any_of(frames.begin(),frames.end(),[&](int n){return n<0 || n/cols>=rows;}))
            throw py::value_error("TRE expected at least one valid sprite sheet frame.");
        a->columns=cols;a->margin=margin;a->spacing=spacing;
        a->atlasWidth=source->width;a->atlasHeight=source->height;
        a->image=source->image;
        a->frames=std::move(frames);
        a->speed(fps);a->loop=loop;a->running=autoplay;
        a->select(0);
        clips2D.push_back(a);
        return a;
    });
}
