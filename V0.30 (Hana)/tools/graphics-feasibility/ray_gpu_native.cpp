#include <iostream>
#include <vector>
#include <cassert>
#include "RayTrace.h"
using GLint=int;using GLuint=unsigned;using GLenum=unsigned;using GLsizei=int;
#define GL_BLEND 0x0BE2
#define GL_DEPTH_TEST 0x0B71
#define GL_SCISSOR_TEST 0x0C11
#define GL_CULL_FACE 0x0B44
#define GL_STENCIL_TEST 0x0B90
#define GL_DITHER 0x0BD0
#define GL_FRAMEBUFFER_SRGB 0x8DB9
#define GL_RASTERIZER_DISCARD 0x8C89
#define GL_READ_FRAMEBUFFER_BINDING 0x8CAA
#define GL_DRAW_FRAMEBUFFER_BINDING 0x8CA6
#define GL_VIEWPORT 0x0BA2
#define GL_CURRENT_PROGRAM 0x8B8D
#define GL_VERTEX_ARRAY_BINDING 0x85B5
#define GL_ACTIVE_TEXTURE 0x84E0
#define GL_TEXTURE0 0x84C0
#define GL_TEXTURE_BINDING_2D 0x8069
#define GL_SAMPLER_BINDING 0x8919
#define GL_POLYGON_MODE 0x0B40
#define GL_PACK_ALIGNMENT 0x0D05
#define GL_UNPACK_ALIGNMENT 0x0CF5
#define GL_PIXEL_PACK_BUFFER_BINDING 0x88ED
#define GL_PIXEL_UNPACK_BUFFER_BINDING 0x88EF
#define GL_PACK_ROW_LENGTH 0x0D02
#define GL_UNPACK_ROW_LENGTH 0x0CF2
#define GL_PACK_SKIP_ROWS 0x0D03
#define GL_PACK_SKIP_PIXELS 0x0D04
#define GL_UNPACK_SKIP_ROWS 0x0CF3
#define GL_UNPACK_SKIP_PIXELS 0x0CF4
#define GL_UNPACK_SWAP_BYTES 0x0CF0
#define GL_FILL 0x1B02
#define GL_FRONT_AND_BACK 0x0408
#define GL_PIXEL_PACK_BUFFER 0x88EB
#define GL_PIXEL_UNPACK_BUFFER 0x88EC
#define GL_READ_FRAMEBUFFER 0x8CA8
#define GL_DRAW_FRAMEBUFFER 0x8CA9
#define GL_TEXTURE_2D 0x0DE1
#define GL_FRAMEBUFFER 0x8D40
#define GL_TEXTURE_MIN_FILTER 0x2801
#define GL_TEXTURE_MAG_FILTER 0x2800
#define GL_NEAREST 0x2600
#define GL_RGBA8 0x8058
#define GL_RGBA 0x1908
#define GL_UNSIGNED_BYTE 0x1401
#define GL_COLOR_ATTACHMENT0 0x8CE0
#define GL_FRAMEBUFFER_COMPLETE 0x8CD5
#define GL_RGBA32F 0x8814
#define GL_FLOAT 0x1406
#define GL_TRIANGLES 4
#define GL_NO_ERROR 0
extern "C" {
void glGetIntegerv(GLenum,GLint*); void glDisable(GLenum);void glEnable(GLenum);
void glPolygonMode(GLenum,GLenum);void glPixelStorei(GLenum,GLint);void glViewport(GLint,GLint,GLsizei,GLsizei);
void glBindTexture(GLenum,GLuint);void glDeleteTextures(GLsizei,const GLuint*);GLenum glGetError();
void glGenTextures(GLsizei,GLuint*);void glTexParameteri(GLenum,GLenum,GLint);
void glTexImage2D(GLenum,GLint,GLint,GLsizei,GLsizei,GLint,GLenum,GLenum,const void*);
void glDrawBuffer(GLenum);void glReadBuffer(GLenum);void glDrawArrays(GLenum,GLint,GLsizei);
void glReadPixels(GLint,GLint,GLsizei,GLsizei,GLenum,GLenum,void*);
void glActiveTexture(GLenum);void glBindSampler(GLuint,GLuint);void glBindBuffer(GLenum,GLuint);
void glBindFramebuffer(GLenum,GLuint);void glUseProgram(GLuint);void glBindVertexArray(GLuint);
void glDeleteProgram(GLuint);void glDeleteVertexArrays(GLsizei,const GLuint*);void glDeleteFramebuffers(GLsizei,const GLuint*);
void glGenVertexArrays(GLsizei,GLuint*);void glGenFramebuffers(GLsizei,GLuint*);
void glFramebufferTexture2D(GLenum,GLenum,GLenum,GLuint,GLint);GLenum glCheckFramebufferStatus(GLenum);
GLint glGetUniformLocation(GLuint,const char*);void glUniform1i(GLint,GLint);void glUniform1f(GLint,float);
void glUniform3f(GLint,float,float,float);void glUniform2f(GLint,float,float);
GLuint glCreateShader(GLenum);void glShaderSource(GLuint,GLsizei,const char* const*,const GLint*);
void glCompileShader(GLuint);void glGetShaderiv(GLuint,GLenum,GLint*);void glGetShaderInfoLog(GLuint,GLsizei,GLsizei*,char*);
GLuint glCreateProgram();void glAttachShader(GLuint,GLuint);void glLinkProgram(GLuint);void glGetProgramiv(GLuint,GLenum,GLint*);void glDeleteShader(GLuint);
void* eglGetProcAddress(const char*);unsigned eglInitialize(void*,int*,int*);unsigned eglBindAPI(unsigned);
unsigned eglChooseConfig(void*,const int*,void**,int,int*);void* eglCreatePbufferSurface(void*,void*,const int*);
void* eglCreateContext(void*,void*,void*,const int*);unsigned eglMakeCurrent(void*,void*,void*,void*);
unsigned eglDestroyContext(void*,void*);unsigned eglDestroySurface(void*,void*);unsigned eglTerminate(void*);
}
struct GL{
#define FN(n) decltype(&gl##n) n=&gl##n;
FN(ActiveTexture) FN(BindSampler) FN(BindBuffer) FN(BindFramebuffer) FN(UseProgram) FN(BindVertexArray)
FN(DeleteProgram) FN(DeleteVertexArrays) FN(DeleteFramebuffers) FN(GenVertexArrays) FN(GenFramebuffers)
FN(FramebufferTexture2D) FN(CheckFramebufferStatus) FN(GetUniformLocation) FN(Uniform1i) FN(Uniform1f)
FN(Uniform3f) FN(Uniform2f)
#undef FN
}gl;
struct Pipeline {static GLuint makeProgram(const char* v,const char* f){
 auto compile=[](GLenum k,const char* src){GLuint sh=glCreateShader(k);glShaderSource(sh,1,&src,nullptr);glCompileShader(sh);int ok;glGetShaderiv(sh,0x8B81,&ok);if(!ok){char log[8192];glGetShaderInfoLog(sh,8192,nullptr,log);throw std::runtime_error(log);}return sh;};
 GLuint vs=compile(0x8B31,v),fs=compile(0x8B30,f),p=glCreateProgram();glAttachShader(p,vs);glAttachShader(p,fs);glLinkProgram(p);glDeleteShader(vs);glDeleteShader(fs);int ok;glGetProgramiv(p,0x8B82,&ok);assert(ok);return p;
}};
#include <memory>
#include <unordered_map>
#define GL_RENDERER 0x1F01
extern "C" const unsigned char* glGetString(GLenum);
extern "C" void glTexSubImage2D(GLenum,GLint,GLint,GLint,GLsizei,GLsizei,GLenum,GLenum,const void*);
namespace metrics { std::unordered_map<GLuint,size_t> bytes; }
void releaseTextures(GLsizei count,const GLuint* textures){glDeleteTextures(count,textures);}
struct Frame {GLuint id=0;};
struct Canvas {std::shared_ptr<Frame> image;};
namespace outputPool {
 // The pbuffer is already the output target for this readback-only test.
 std::shared_ptr<Canvas> acquire(int w,int h){assert(w==65&&h==65);return std::make_shared<Canvas>();}
}
#include "RayGpu.h"
int main(){
 auto plat=reinterpret_cast<void*(*)(unsigned,void*,const int*)>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
 void* d=plat(0x31DD,nullptr,nullptr);assert(d&&eglInitialize(d,nullptr,nullptr)&&eglBindAPI(0x30A2));
 int conf[]={0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038};void* cfg=nullptr;int n;
 assert(eglChooseConfig(d,conf,&cfg,1,&n)&&n==1);
 int ps[]={0x3057,65,0x3056,65,0x3038};int ca[]={0x3098,3,0x30FB,3,0x30FD,1,0x3038};
 void* s=eglCreatePbufferSurface(d,cfg,ps);void* c=eglCreateContext(d,cfg,nullptr,ca);assert(s&&c&&eglMakeCurrent(d,s,s,c));
 using namespace blue::raytrace;
 Camera cam;Settings set;set.width=set.height=65;set.light={1,0,1};
 Triangle white{{-3,-3,-4},{3,-3,-4},{0,3,-4},{},{},{},Material{}};
 Triangle blocker{{1.7,-.5,-2},{2.3,-.5,-2},{2,.5,-2},{},{},{},Material{}};
 glEnable(GL_BLEND);glViewport(1,2,3,4);glActiveTexture(0x84C2);glPixelStorei(GL_PACK_ALIGNMENT,8);
 auto render=[&](std::vector<Triangle> triangles){
    std::string backend,device;
    return rayGpu::render(triangles,cam,set,nullptr,0,"gpu",backend,device);
 };
 auto a=render({white}),b=render({white,blocker});
 auto idx=(32*65+32)*4;std::cout<<int(a[idx])<<" "<<int(b[idx])<<"\n";assert(a[idx]==195&&b[idx]==51);
 GLint viewport[4],active,blend,pack;glGetIntegerv(GL_VIEWPORT,viewport);glGetIntegerv(GL_ACTIVE_TEXTURE,&active);glGetIntegerv(GL_BLEND,&blend);glGetIntegerv(GL_PACK_ALIGNMENT,&pack);
 assert(viewport[0]==1&&viewport[1]==2&&viewport[2]==3&&viewport[3]==4&&active==0x84C2&&blend&&pack==8);assert(glGetError()==0);
 auto mirror=white;mirror.material.lit=false;mirror.material.reflectivity=1;
 auto behind=white;for(auto* p:{&behind.a,&behind.b,&behind.c})(*p)[2]=2;behind.material.lit=false;behind.material.color={1,0,0};
 auto r=render({mirror,behind});assert(r[idx]==255&&r[idx+1]==0&&r[idx+2]==0);
 std::vector<Triangle> large(1500,white);
 for(size_t i=1;i<large.size();++i)for(auto* p:{&large[i].a,&large[i].b,&large[i].c})(*p)[0]+=double(i)*20;
 large.push_back(blocker);large.back().material.opacity=.5;
 auto image=render(large);assert(image[idx]==123);
 rayGpu::cache.reset();
 std::cout<<"TRE_GPU_NATIVE_HEADER_OK\n";
 eglMakeCurrent(d,nullptr,nullptr,nullptr);eglDestroyContext(d,c);eglDestroySurface(d,s);eglTerminate(d);
}
