#pragma once
// A queued 3D submission retains its frame. Reuse storage on normal updates,
// allocating a second texture only for edits between draws of the same frame.
void flushHud();
void requireGL();
extern GLuint hudTexture;
struct LiveFrame {
    GLuint id=0;
    std::uint64_t revision=0;
    const char* format="rgba8";
    ~LiveFrame() {
        if (g_glAlive && id) {
            if (hudTexture==id) flushHud();
            releaseTextures(1,&id);
        }
    }
};
struct Canvas;
std::unordered_set<Canvas*> canvases;
struct Canvas {
    std::shared_ptr<LiveFrame> image;
    int width=0,height=0;
    std::array<float,4> rect{0,0,1,1};
    bool closed=false;
    Canvas(){canvases.insert(this);}
    Canvas(const Canvas&)=delete;
    virtual ~Canvas(){canvases.erase(this);}
    virtual void advance() {}
    virtual void unload() { closed=true; image.reset(); }
    void check() const {
        if (closed) throw std::runtime_error("TRE cannot use unloaded text or video or texture. Load it again after quit().");
    }
    void publish(const blue::Image& data) {
        check();
        if (image && image.unique() && width==data.width && height==data.height) {
            if (hudTexture==image->id) flushHud();
            glBindTexture(GL_TEXTURE_2D,image->id);
            glPixelStorei(GL_UNPACK_ALIGNMENT,1);
            glTexSubImage2D(GL_TEXTURE_2D,0,0,0,width,height,GL_RGBA,GL_UNSIGNED_BYTE,data.rgba.data());
        } else {
            auto replacement=std::make_shared<LiveFrame>();
            replacement->id=uploadImage(data,GL_CLAMP_TO_EDGE,"TRE text or video");
            image=std::move(replacement);
            width=data.width; height=data.height;
        }
        image->revision=++nextRevision;
    }
};
std::shared_ptr<Canvas> liveSource(py::handle value) {
    if (!py::isinstance<Canvas>(value)) return {};
    auto src=py::cast<std::shared_ptr<Canvas>>(value);
    src->check();
    return src;
}
