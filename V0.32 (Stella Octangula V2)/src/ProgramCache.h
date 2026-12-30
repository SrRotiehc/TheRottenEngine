#pragma once
// Optional driver program binaries. Never delay a game if the cache is
// unavailable, stale or read-only. Only use a trusted, private cache directory.
namespace binaries {
std::uint64_t hits=0,writes=0;
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
using Read=void (APIENTRY *)(GLuint,GLenum,const void*,GLsizei);
using Write=void (APIENTRY *)(GLuint,GLsizei,GLsizei*,GLenum*,void*);
using Hint=void (APIENTRY *)(GLuint,GLenum,GLint);
struct Ticket {
    Read read=nullptr;
    Write write=nullptr;
    Hint hint=nullptr;
    std::filesystem::path file;
    Ticket(const char* vs,const char* fs){
        auto dir=SDL_getenv("TRE_SHADER_CACHE");
        if(!dir || !*dir)return;
        if(!SDL_GL_ExtensionSupported("GL_ARB_get_program_binary"))return;
        read=reinterpret_cast<Read>(SDL_GL_GetProcAddress("glProgramBinary"));
        write=reinterpret_cast<Write>(SDL_GL_GetProcAddress("glGetProgramBinary"));
        hint=reinterpret_cast<Hint>(SDL_GL_GetProcAddress("glProgramParameteri"));
        if(!read || !write || !hint)return;
        GLint n=0;glGetIntegerv(0x87FE,&n);
        if(n<1)return;
        std::uint64_t key=14695981039346656037ULL;
        auto append=[&](const char* str){
            if(!str)return;
            do{key=(key^static_cast<unsigned char>(*str))*1099511628211ULL;}while(*str++);
        };
        for(auto token:{GL_VENDOR,GL_RENDERER,GL_VERSION})
            append(reinterpret_cast<const char*>(glGetString(token)));
        append(vs);append(fs);
        try {
            auto root=std::filesystem::u8path(dir);
            std::filesystem::create_directories(root);
            file=root/(std::to_string(key)+".tre-gl");
        }catch(const std::exception&){}
    }
    GLuint load(){
        if(file.empty())return 0;
        std::ifstream in(file,std::ios::binary);
        GLenum format=0;std::uint32_t length=0;
        if(!in.read(reinterpret_cast<char*>(&format),4) ||
           !in.read(reinterpret_cast<char*>(&length),4) || !length || length>33554432)return 0;
        std::vector<char> bytes(length);
        if(!in.read(bytes.data(),length) || in.peek()!=EOF)return 0;
        auto id=gl.CreateProgram();
        read(id,format,bytes.data(),GLsizei(length));
        GLint linked=0;gl.GetProgramiv(id,GL_LINK_STATUS,&linked);
        if(linked){++hits;return id;}
        gl.DeleteProgram(id);
        (void)glGetError();
        return 0;
    }
    void before(GLuint id){if(!file.empty())hint(id,0x8257,GL_TRUE);}
    void save(GLuint id){
        if(file.empty())return;
        GLint n=0;gl.GetProgramiv(id,0x8741,&n);
        if(n<=0 || n>33554432)return;
        std::vector<char> bytes(n);
        GLsizei length=0;GLenum format=0;
        write(id,n,&length,&format,bytes.data());
        if(length<=0)return;
        auto tmp=file;tmp+="."+std::to_string(SDL_GetPerformanceCounter())+".part";
        std::ofstream out(tmp,std::ios::binary|std::ios::trunc);
        out.write(reinterpret_cast<const char*>(&format),4);
        out.write(reinterpret_cast<const char*>(&length),4);
        out.write(bytes.data(),length);
        out.close();
        std::error_code ec;
        if(out)std::filesystem::rename(tmp,file,ec);
        if(!out || ec)std::filesystem::remove(tmp,ec);
        else ++writes;
    }
};
#else
struct Ticket {
    Ticket(const char*,const char*){}
    GLuint load(){return 0;}
    void before(GLuint){}
    void save(GLuint){}
};
#endif
}
