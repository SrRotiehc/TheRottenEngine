#pragma once
#include <string>
#include <stdexcept>
// Android backend uses the actual GLES 3.2 API, never desktop GL headers
// or a fake driver profile. Desktop OpenGL is unchanged unless explicitly
// building the experimental GLES backend.
#if defined(TRE_EXPERIMENTAL_GLES30) && !defined(__ANDROID__) && !defined(TRE_EXPERIMENTAL_GLES)
#error TRE_EXPERIMENTAL_GLES30 requires the GLES backend
#endif
#if defined(__ANDROID__) || defined(TRE_EXPERIMENTAL_GLES)
#define TRE_GLES_BACKEND 1
#include <GLES3/gl32.h>
// Some desktop-shaped types/constants remain in shared state code, but
// unsupported operations are never dispatched on the ES backend.
using PFNGLGETQUERYOBJECTUI64VPROC=void (GL_APIENTRY *)(GLuint,GLenum,GLuint64*);
inline constexpr GLenum GL_TIME_ELAPSED=0x88BF;
inline constexpr GLenum GL_FILL=0x1B02,GL_LINE=0x1B01;
inline constexpr GLenum GL_RGBA16=0x805B; // EXT_texture_norm16 only
inline void glPolygonMode(GLenum,GLenum mode){
    if(mode!=GL_FILL)throw std::runtime_error("TRE wireframe is not available on the GLES backend.");
}
inline void glDepthRange(double a,double b){glDepthRangef(float(a),float(b));}
inline void glDrawBuffer(GLenum buffer){glDrawBuffers(1,&buffer);}
inline std::string glesShaderSource(const char* source){
    std::string text(source);
    const std::string version="#version 330 core";
    if(text.compare(0,version.size(),version)==0)
        text.replace(0,version.size(),
#ifdef TRE_EXPERIMENTAL_GLES30
            "#version 300 es\n#define TRE_CPU_SKINNING_ONLY\nprecision highp float;\nprecision highp int;\n"
            "precision highp sampler2D;"
#else
            "#version 320 es\nprecision highp float;\nprecision highp int;\n"
            "precision highp sampler2D;\nprecision highp samplerBuffer;"
#endif
        );
    return text;
}
#else
#include <SDL2/SDL_opengl.h>
#endif
