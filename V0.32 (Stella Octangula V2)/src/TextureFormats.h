#pragma once
// Explicit, sized GPU storage. Legacy file decoders and live canvases continue
// uploading RGBA8. Compressed uploads take pre-encoded blocks, not images.
namespace textureFormats {
struct Format {
    const char* name;
    GLenum internal, channels, type;
    unsigned stride; // bytes per pixel, or bytes per 4x4 compressed block
    bool compressed=false;
    unsigned scalar=1;
    bool floating=false;
};
constexpr Format formats[]={
    {"r8",       GL_R8,       GL_RED, GL_UNSIGNED_BYTE, 1},
    {"rg8",      GL_RG8,      GL_RG,  GL_UNSIGNED_BYTE, 2},
    {"rgb8",     GL_RGB8,     GL_RGB, GL_UNSIGNED_BYTE, 3},
    {"rgba8",    GL_RGBA8,    GL_RGBA,GL_UNSIGNED_BYTE, 4},
    {"rgba16",   GL_RGBA16,   GL_RGBA,GL_UNSIGNED_SHORT,8,false,2},
    {"rgba16f", GL_RGBA16F,  GL_RGBA,GL_HALF_FLOAT,    8,false,2,true},
    {"rgba32f", GL_RGBA32F,  GL_RGBA,GL_FLOAT,        16,false,4,true},
    // GL_COMPRESSED_RGBA_S3TC_DXT1_EXT / DXT5_EXT are not core.
    {"bc1",     0x83f1,     0,      0,              8,true},
    {"bc3",     0x83f3,     0,      0,             16,true},
};

std::vector<GLint> compressedFormats(){
    GLint count=0;
    glGetIntegerv(GL_NUM_COMPRESSED_TEXTURE_FORMATS,&count);
    std::vector<GLint> supported;
    if(count>0 && count<=4096){
        supported.resize(std::size_t(count));
        glGetIntegerv(GL_COMPRESSED_TEXTURE_FORMATS,supported.data());
        if(glGetError()!=GL_NO_ERROR)supported.clear();
    }
    // Some drivers advertise the DXT extension but omit the alpha variant
    // of DXT1 from GL_COMPRESSED_TEXTURE_FORMATS. Extension support also
    // guarantees these sized formats; the actual upload is verified below.
    GLint extensions=0;
    glGetIntegerv(GL_NUM_EXTENSIONS,&extensions);
    if(extensions>0 && extensions<=16384){
        for(GLint i=0;i<extensions;++i){
            auto* value=gl.GetStringi(GL_EXTENSIONS,GLuint(i));
            if(!value)continue;
            const std::string ext(reinterpret_cast<const char*>(value));
            if(ext=="GL_EXT_texture_compression_s3tc" || ext=="GL_EXT_texture_compression_dxt1")
                supported.push_back(0x83f1);
            if(ext=="GL_EXT_texture_compression_s3tc" || ext=="GL_ANGLE_texture_compression_dxt5")
                supported.push_back(0x83f3);
        }
    }
    return supported;
}
bool supported(const Format& format,const std::vector<GLint>& compressed){
#ifdef TRE_GLES_BACKEND
    if(format.internal==GL_RGBA16 && !GLCapabilities::extension("GL_EXT_texture_norm16"))return false;
    if(format.internal==GL_RGBA32F && !GLCapabilities::extension("GL_OES_texture_float_linear"))return false;
#endif
    return !format.compressed || std::find(compressed.begin(),compressed.end(),
                                          GLint(format.internal))!=compressed.end();
}
std::vector<std::string> list(){
#ifdef TRE_WEB_EXPERIMENT
    checkTextureThread();
    return {"r8","rg8","rgb8","rgba8"};
#endif
    checkTextureThread();
#ifdef TRE_EXPERIMENTAL_GLES30
    return {}; // verified sized-format introspection requires ES 3.1+.
#endif
    while(glGetError()!=GL_NO_ERROR){}
    auto compressed=compressedFormats();
    std::vector<std::string> names;
    for(auto& format:formats)if(supported(format,compressed))names.emplace_back(format.name);
    return names;
}

std::size_t payload(const Format& format,int w,int h){
    if(w<=0 || h<=0 || unsigned(w)>textureLimit() || unsigned(h)>textureLimit() ||
       std::uint64_t(w)*h>8192ull*8192ull)
        throw py::value_error("TRE invalid or oversized texture dimensions.");
    std::uint64_t count=format.compressed ?
        std::uint64_t((w+3)/4)*((h+3)/4)*format.stride :
        std::uint64_t(w)*h*format.stride;
    if(count>256ull*1024*1024)
        throw py::value_error("TRE texture payload exceeds 256 MiB.");
    return std::size_t(count);
}

void validateFloats(const Format& format,const py::bytes& pixels){
    if(!format.floating)return;
    auto data=reinterpret_cast<const unsigned char*>(pixels.c_str());
    // Reject NaN/Inf by inspecting the little-endian IEEE exponent, without
    // unaligned float pointer casts or conversion through Python.
    for(std::size_t i=0;i<pixels.size();i+=format.scalar){
        bool nonfinite=format.scalar==2 ?
            ((data[i+1]&0x7c)==0x7c) :
            ((data[i+3]&0x7f)==0x7f && (data[i+2]&0x80)!=0);
        if(nonfinite)throw py::value_error("TRE float texture contains a non-finite component.");
    }
}

std::shared_ptr<Canvas> create(int w,int h,const py::bytes& pixels,const std::string& name){
    checkTextureThread();
#ifdef TRE_EXPERIMENTAL_GLES30
    if(!allowCompatibility || (name!="bc1" && name!="bc3" && name!="rgba8"))
        throw py::value_error("TRE explicit GPU texture storage is not available in experimental GLES 3.0.");
#endif
    const Format* format=nullptr;
    for(auto& item:formats)if(name==item.name){format=&item;break;}
    if(!format)throw py::value_error("TRE unknown explicit texture format; see textureFormats().");
#ifndef TRE_WEB_EXPERIMENT
    if(allowCompatibility && format->compressed &&
#ifdef TRE_EXPERIMENTAL_GLES30
       true
#else
       !supported(*format,compressedFormats())
#endif
    ){
        if(pixels.size()!=payload(*format,w,h))throw py::value_error("Invalid BC payload size");
        auto raw=blue::decodeBlocks(reinterpret_cast<const std::uint8_t*>(pixels.c_str()),pixels.size(),w,h,name=="bc3",textureLimit());
        return create(w,h,py::bytes(reinterpret_cast<const char*>(raw.rgba.data()),raw.rgba.size()),"rgba8");
    }
#endif
#ifdef TRE_WEB_EXPERIMENT
    if(format->compressed || format->scalar!=1)
        throw py::value_error("TRE WebGL raw texture format unavailable; see textureFormats().");
#endif
    auto count=payload(*format,w,h);
    if(pixels.size()!=count)
        throw py::value_error("TRE texture payload size does not match its dimensions and format.");
    if(format->compressed
#ifdef TRE_GLES_BACKEND
       || format->internal==GL_RGBA16 || format->internal==GL_RGBA32F
#endif
    ){
        while(glGetError()!=GL_NO_ERROR){}
        if(!supported(*format,format->compressed?compressedFormats():std::vector<GLint>{}))
            throw std::runtime_error(std::string("TRE GPU does not expose ")+
                (format->compressed?"compressed texture format ":"texture format ")+name+
                "; see textureFormats().");
    }
    validateFloats(*format,pixels);
    auto canvas=std::make_shared<Canvas>();
    auto storage=std::make_shared<LiveFrame>();
    // Do not leave a modified unpack state or binding behind. Pixel bytes
    // always come from CPU memory; an external PBO cannot reinterpret them.
    GLint oldTexture=0,oldBuffer=0,alignment=0,rowLength=0,skipRows=0,skipPixels=0,swapBytes=0;
    while(glGetError()!=GL_NO_ERROR){}
    glGetIntegerv(GL_TEXTURE_BINDING_2D,&oldTexture);
    glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&oldBuffer);
    glGetIntegerv(GL_UNPACK_ALIGNMENT,&alignment);
    glGetIntegerv(GL_UNPACK_ROW_LENGTH,&rowLength);
    glGetIntegerv(GL_UNPACK_SKIP_ROWS,&skipRows);
    glGetIntegerv(GL_UNPACK_SKIP_PIXELS,&skipPixels);
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
    glGetIntegerv(GL_UNPACK_SWAP_BYTES,&swapBytes);
#endif
    glGenTextures(1,&storage->id);
    glBindTexture(GL_TEXTURE_2D,storage->id);
    gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
    glPixelStorei(GL_UNPACK_SKIP_ROWS,0);
    glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
    const std::uint16_t native=1;
    const bool bigEndian=*reinterpret_cast<const unsigned char*>(&native)==0;
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
    glPixelStorei(GL_UNPACK_SWAP_BYTES,!format->compressed && format->scalar>1 && bigEndian);
#endif
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
    if(format->compressed){
        gl.CompressedTexImage2D(GL_TEXTURE_2D,0,format->internal,w,h,0,
                                GLsizei(count),pixels.c_str());
    }else{
        glTexImage2D(GL_TEXTURE_2D,0,format->internal,w,h,0,
                     format->channels,format->type,pixels.c_str());
    }
    GLint actual=0,compressed=0;
#if !defined(TRE_EXPERIMENTAL_GLES30) && !defined(TRE_WEB_EXPERIMENT)
    glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_INTERNAL_FORMAT,&actual);
    glGetTexLevelParameteriv(GL_TEXTURE_2D,0,GL_TEXTURE_COMPRESSED,&compressed);
#endif
    GLenum error=glGetError();
    glPixelStorei(GL_UNPACK_ALIGNMENT,alignment);
    glPixelStorei(GL_UNPACK_ROW_LENGTH,rowLength);
    glPixelStorei(GL_UNPACK_SKIP_ROWS,skipRows);
    glPixelStorei(GL_UNPACK_SKIP_PIXELS,skipPixels);
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
    glPixelStorei(GL_UNPACK_SWAP_BYTES,swapBytes);
#endif
    gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER,GLuint(oldBuffer));
    glBindTexture(GL_TEXTURE_2D,GLuint(oldTexture));
    if(!storage->id || error!=GL_NO_ERROR
#if !defined(TRE_WEB_EXPERIMENT) && !defined(TRE_EXPERIMENTAL_GLES30)
       || GLenum(actual)!=format->internal || bool(compressed)!=format->compressed
#endif
    )
        throw std::runtime_error("TRE could not allocate requested GPU texture format "+name+
                                 "; no fallback was used.");
    storage->format=format->name;
    storage->revision=++nextRevision;
    metrics::bytes[storage->id]=count;
    canvas->image=std::move(storage);
    canvas->width=w;
    canvas->height=h;
    return canvas;
}
void bind(py::module_& m){
    m.def("textureFormats",&list);
    m.def("createTexture",&create,py::arg("width"),py::arg("height"),py::arg("pixels"),
          py::arg("format")="rgba8");
}
} // namespace textureFormats
