#pragma once
#include <GLES3/gl3.h>
#include <stdexcept>
#include <string>

// Unsupported desktop-only features fail rather than silently succeed.
// This experimental backend uses CPU skinning, never texture buffers.
#define GL_TEXTURE_BUFFER 0x8C2A
#define GL_MAX_TEXTURE_BUFFER_SIZE 0x8C2B
#define GL_TIME_ELAPSED 0x88BF
#define GL_LINE 0x1B01
#define GL_FILL 0x1B02
#define GL_RGBA16 0x805B
#define GL_TEXTURE_INTERNAL_FORMAT 0x1003
#define GL_TEXTURE_COMPRESSED 0x86A1
inline void glGetTexLevelParameteriv(GLenum,GLint,GLenum,GLint*){throw std::runtime_error("TRE WebGL experiment raw texture querying unavailable");}
using PFNGLTEXBUFFERPROC=void(*)(GLenum,GLenum,GLuint);
using PFNGLGETQUERYOBJECTUI64VPROC=void(*)(GLuint,GLenum,GLuint64*);
using PFNGLGETBUFFERSUBDATAPROC=void(*)(GLenum,GLintptr,GLsizeiptr,void*);
inline void glTexBuffer(GLenum,GLenum,GLuint){throw std::runtime_error("TRE WebGL2 does not support texture-buffer skinning");}
inline void glGetQueryObjectui64v(GLuint,GLenum,GLuint64*){throw std::runtime_error("TRE WebGL2 GPU timer is not implemented");}
extern "C" void glGetBufferSubData(GLenum,GLintptr,GLsizeiptr,void*);
inline void glDrawBuffer(GLenum buffer){glDrawBuffers(1,&buffer);}
inline void glDepthRange(double a,double b){glDepthRangef(float(a),float(b));}
inline void glPolygonMode(GLenum,GLenum mode){
    if(mode!=GL_FILL)throw std::runtime_error("TRE WebGL2 wireframe mode is unavailable");
}
inline std::string webShader(const char* source){
    std::string s(source);
    const std::string version="#version 330 core";
    if(s.rfind(version,0)==0)
        s.replace(0,version.size(),"#version 300 es\nprecision highp float;\nprecision highp int;\nprecision highp sampler2D;\n#define TRE_WEB_CPU_SKIN");
    return s;
}
