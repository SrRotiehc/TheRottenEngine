#pragma once
#include <cstring>
// Included after frame/layer rendering and texture helpers are defined.
// Export only the current TRE render target, never the OS desktop.
namespace imageExport {
blue::Image fromRGBA(int w,int h,const py::bytes& rgba,unsigned limit){
    if(w<=0 || h<=0 || unsigned(w)>limit || unsigned(h)>limit ||
       std::uint64_t(w)*h>8192ull*8192ull)
        throw py::value_error("TRE invalid or oversized RGBA image dimensions.");
    const auto count=std::size_t(w)*h*4;
    if(rgba.size()!=count)
        throw py::value_error("TRE expected width*height*4 RGBA bytes (top row first).");
    blue::Image img;
    img.allocate(unsigned(w),unsigned(h),limit);
    std::memcpy(img.rgba.data(),rgba.c_str(),count);
    return img;
}

std::shared_ptr<Canvas> createImage(int w,int h,const py::bytes& rgba){
    checkTextureThread();
    auto img=fromRGBA(w,h,rgba,textureLimit());
    // Preserve alpha. Match file-loaded texture edge filtering behavior.
    img.extendEdges();
    auto result=std::make_shared<Canvas>();
    result->publish(img);
    return result;
}

py::tuple captureFrame(){
    checkTextureThread();
    // Exactly the same flush/effect order as engineFlip. Starting a fresh
    // frame deliberately clears its background; this is not a previous-frame
    // screenshot API. Further draws can change the captured image.
    clearFrame();
    finishLayers();
    effects::finish();
    // With no explicit setResolution(), the engine draws directly into the
    // window framebuffer. A render target (including an offscreen camera)
    // uses its own dimensions; a window uses its actual drawable size.
    const GLuint framebuffer=sceneTarget.fbo;
    int width=sceneTarget.width,height=sceneTarget.height;
    if(!framebuffer)SDL_GL_GetDrawableSize(g_window,&width,&height);
    if(width<=0 || height<=0)
        throw std::runtime_error("TRE captureFrame(): no drawable surface.");
    blue::Image image;
    image.allocate(unsigned(width),unsigned(height),textureLimit());

    GLint oldFramebuffer=0, oldReadBuffer=0, oldBuffer=0;
    GLint alignment=0,rowLength=0,skipRows=0,skipPixels=0;
    while(glGetError()!=GL_NO_ERROR){}
    glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&oldFramebuffer);
    glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING,&oldBuffer);
    glGetIntegerv(GL_PACK_ALIGNMENT,&alignment);
    glGetIntegerv(GL_PACK_ROW_LENGTH,&rowLength);
    glGetIntegerv(GL_PACK_SKIP_ROWS,&skipRows);
    glGetIntegerv(GL_PACK_SKIP_PIXELS,&skipPixels);
    gl.BindFramebuffer(GL_READ_FRAMEBUFFER,framebuffer);
    glGetIntegerv(GL_READ_BUFFER,&oldReadBuffer);
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_GLES_BACKEND)
    glReadBuffer(framebuffer?GL_COLOR_ATTACHMENT0:GL_BACK);
#else
    GLint doubleBuffered=GL_FALSE;
    if(!framebuffer)glGetIntegerv(GL_DOUBLEBUFFER,&doubleBuffered);
    glReadBuffer(framebuffer?GL_COLOR_ATTACHMENT0:(doubleBuffered?GL_BACK:GL_FRONT));
#endif
    gl.BindBuffer(GL_PIXEL_PACK_BUFFER,0);
    glPixelStorei(GL_PACK_ALIGNMENT,1);
    glPixelStorei(GL_PACK_ROW_LENGTH,0);
    glPixelStorei(GL_PACK_SKIP_ROWS,0);
    glPixelStorei(GL_PACK_SKIP_PIXELS,0);
    glReadPixels(0,0,image.width,image.height,GL_RGBA,GL_UNSIGNED_BYTE,image.rgba.data());
    GLenum error=glGetError();
    glPixelStorei(GL_PACK_ALIGNMENT,alignment);
    glPixelStorei(GL_PACK_ROW_LENGTH,rowLength);
    glPixelStorei(GL_PACK_SKIP_ROWS,skipRows);
    glPixelStorei(GL_PACK_SKIP_PIXELS,skipPixels);
    gl.BindBuffer(GL_PIXEL_PACK_BUFFER,GLuint(oldBuffer));
    glReadBuffer(GLenum(oldReadBuffer));
    gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(oldFramebuffer));
    if(error!=GL_NO_ERROR)
        throw std::runtime_error("TRE captureFrame(): OpenGL pixel readback failed.");
    // GL rows are bottom-up, while engine image inputs are top-down.
    const std::size_t row=std::size_t(image.width)*4;
    for(int y=0;y<image.height/2;++y)
        std::swap_ranges(image.rgba.begin()+std::size_t(y)*row,
                         image.rgba.begin()+std::size_t(y+1)*row,
                         image.rgba.begin()+std::size_t(image.height-1-y)*row);
    // The displayed image is composited against a background; framebuffer
    // destination alpha under blending isn't a transparency mask.
    for(std::size_t i=3;i<image.rgba.size();i+=4)image.rgba[i]=255;
    return py::make_tuple(image.width,image.height,
        py::bytes(reinterpret_cast<const char*>(image.rgba.data()),image.rgba.size()));
}

void bind(py::module_& m){
    m.def("createImage",&createImage,py::arg("width"),py::arg("height"),py::arg("rgba"));
    m.def("captureFrame",&captureFrame);
    m.def("_encodeJpeg",[](int w,int h,const py::bytes& rgba,int quality){
        auto img=fromRGBA(w,h,rgba,16384);
        auto bytes=blue::encodeJpeg(img,quality);
        return py::bytes(reinterpret_cast<const char*>(bytes.data()),bytes.size());
    });
}
} // namespace imageExport
