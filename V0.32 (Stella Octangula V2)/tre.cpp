#include <nanobind/nanobind.h>
#include "src/Primitives.h"
#include "src/MeshExtract.h"
#include "src/Physics.h"
#include "src/Air.h"
#include "src/Animation.h"
#include "src/Skin.h"
#include "src/ShadowRegion.h"
#include "src/StallTrace.h"
#include "src/FrameWait.h"
#include <unordered_set>
#include "src/Audio.h"
#include "src/Window.h"
#include "src/MouseLock.h"
#include "src/Lighting.h"
#include "src/Gpu.h"
#include "TreIcon.h"
#include <functional>
#if !defined(TRE_WEB_EXPERIMENT) && !defined(__ANDROID__)
#include <filesystem>
#include <fstream>
#include <future>
#endif
#include <bitset>
#include "HanaSource.h"
#include <limits>
#include <cctype>
#include <unordered_map>
#include <cstdint>
#include <nanobind/stl/array.h>
#include <nanobind/stl/optional.h>
#include <nanobind/stl/shared_ptr.h>
#include <nanobind/stl/string.h>
#include <nanobind/stl/tuple.h>
#include <nanobind/stl/vector.h>
namespace py = nanobind;

#ifdef __ANDROID__
#include <sys/syscall.h>
#include <unistd.h>
#include <fcntl.h>
#include <cerrno>
#endif
#include <SDL2/SDL.h>
#if defined(__linux__) && !defined(__ANDROID__) && SDL_VERSION_ATLEAST(2,24,0)
#pragma weak SDL_ResetHint
#endif
#ifdef TRE_WEB_EXPERIMENT
#include "src/WebGLBridge.h"
#else
#include "src/GlesBackend.h"
#endif
#include <cstring>
#include "src/InputDevices.h"
#include "src/AndroidBridge.h"
#ifdef TRE_WEB_EXPERIMENT
namespace blue::audioInput {
inline void shutdown(){}
inline void bind(py::module_& m){
    m.def("audioInputDevices",[](){throw std::runtime_error("TRE WebGL experiment does not support microphone input");});
    m.def("openAudioInput",[](py::args,py::kwargs){throw std::runtime_error("TRE WebGL experiment does not support microphone input");});
}
}
#else
#include "src/AudioInput.h"
#endif
#include <iostream>
#include <string>
#include <tuple>
#include <array>
#include <memory>
#include <stdexcept>
#include <cmath>
#include <cstddef>
#include <vector>
#include <algorithm>
#include <chrono>
#include <atomic>
#include <optional>
#include <sstream>

// See src/Shaders.h for the camera and reflective shadow passes.
//OpenGL functions that SDL_opengl.h only declares as types (buffers, VAOs and shaders are OpenGL 2.0/3.0).
//They are asked to the driver with SDL_GL_GetProcAddress once the context exists and are called like gl.GenBuffers(...)
#ifdef TRE_WEB_EXPERIMENT
using ActiveTextureFn=void (*)(GLenum);
#define TRE_GL_DESKTOP_FUNCTIONS(X) X(PFNGLGETBUFFERSUBDATAPROC,GetBufferSubData)
#elif defined(TRE_GLES_BACKEND)
using ActiveTextureFn=PFNGLACTIVETEXTUREPROC;
#define TRE_GL_DESKTOP_FUNCTIONS(X)
#else
using ActiveTextureFn=void (APIENTRY *)(GLenum);
#define TRE_GL_DESKTOP_FUNCTIONS(X) X(PFNGLGETBUFFERSUBDATAPROC,GetBufferSubData)
#endif
#ifdef TRE_EXPERIMENTAL_GLES30
#define TRE_GL_TEXTURE_BUFFER(X)
#else
#define TRE_GL_TEXTURE_BUFFER(X) X(PFNGLTEXBUFFERPROC,TexBuffer)
#endif
#define GL_FUNCTION_LIST(X) \
    X(PFNGLGENQUERIESPROC,GenQueries) \
    X(PFNGLDELETEQUERIESPROC,DeleteQueries) \
    X(PFNGLBEGINQUERYPROC,BeginQuery) \
    X(PFNGLENDQUERYPROC,EndQuery) \
    X(PFNGLGETQUERYOBJECTUIVPROC,GetQueryObjectuiv) \
    X(PFNGLGETQUERYIVPROC,GetQueryiv) \
    X(ActiveTextureFn,ActiveTexture) \
    X(PFNGLDRAWELEMENTSINSTANCEDPROC,DrawElementsInstanced) \
    X(PFNGLVERTEXATTRIBDIVISORPROC,VertexAttribDivisor) \
    X(PFNGLGENSAMPLERSPROC,GenSamplers) \
    X(PFNGLDELETESAMPLERSPROC,DeleteSamplers) \
    X(PFNGLBINDSAMPLERPROC,BindSampler) \
    X(PFNGLSAMPLERPARAMETERIPROC,SamplerParameteri) \
    TRE_GL_TEXTURE_BUFFER(X) \
    X(PFNGLCOMPRESSEDTEXIMAGE2DPROC,CompressedTexImage2D) \
    X(PFNGLGETSTRINGIPROC,GetStringi) \
    X(PFNGLGENFRAMEBUFFERSPROC,GenFramebuffers) \
    X(PFNGLDELETEFRAMEBUFFERSPROC,DeleteFramebuffers) \
    X(PFNGLBINDFRAMEBUFFERPROC,BindFramebuffer) \
    X(PFNGLFRAMEBUFFERTEXTURE2DPROC,FramebufferTexture2D) \
    X(PFNGLDRAWBUFFERSPROC,DrawBuffers) \
    X(PFNGLCHECKFRAMEBUFFERSTATUSPROC,CheckFramebufferStatus) \
    X(PFNGLBLITFRAMEBUFFERPROC,BlitFramebuffer) \
    TRE_GL_DESKTOP_FUNCTIONS(X) \
    X(PFNGLGENBUFFERSPROC,GenBuffers) \
    X(PFNGLBINDBUFFERPROC,BindBuffer) \
    X(PFNGLBUFFERDATAPROC,BufferData) \
    X(PFNGLDELETEBUFFERSPROC,DeleteBuffers) \
    X(PFNGLGENVERTEXARRAYSPROC,GenVertexArrays) \
    X(PFNGLBINDVERTEXARRAYPROC,BindVertexArray) \
    X(PFNGLDELETEVERTEXARRAYSPROC,DeleteVertexArrays) \
    X(PFNGLENABLEVERTEXATTRIBARRAYPROC,EnableVertexAttribArray) \
    X(PFNGLVERTEXATTRIBPOINTERPROC,VertexAttribPointer) \
    X(PFNGLCREATESHADERPROC,CreateShader) \
    X(PFNGLSHADERSOURCEPROC,ShaderSource) \
    X(PFNGLCOMPILESHADERPROC,CompileShader) \
    X(PFNGLGETSHADERIVPROC,GetShaderiv) \
    X(PFNGLGETSHADERINFOLOGPROC,GetShaderInfoLog) \
    X(PFNGLDELETESHADERPROC,DeleteShader) \
    X(PFNGLCREATEPROGRAMPROC,CreateProgram) \
    X(PFNGLATTACHSHADERPROC,AttachShader) \
    X(PFNGLLINKPROGRAMPROC,LinkProgram) \
    X(PFNGLGETPROGRAMIVPROC,GetProgramiv) \
    X(PFNGLGETPROGRAMINFOLOGPROC,GetProgramInfoLog) \
    X(PFNGLDELETEPROGRAMPROC,DeleteProgram) \
    X(PFNGLUSEPROGRAMPROC,UseProgram) \
    X(PFNGLGETUNIFORMLOCATIONPROC,GetUniformLocation) \
    X(PFNGLBLENDFUNCSEPARATEPROC,BlendFuncSeparate) \
    X(PFNGLUNIFORM1IPROC,Uniform1i) \
    X(PFNGLUNIFORM1FPROC,Uniform1f) \
    X(PFNGLUNIFORM2FPROC,Uniform2f) \
    X(PFNGLUNIFORM4FVPROC,Uniform4fv) \
    X(PFNGLUNIFORM3FPROC,Uniform3f) \
    X(PFNGLUNIFORMMATRIX4FVPROC,UniformMatrix4fv)

#ifdef _WIN32
// Resolve even GL 1.1 from SDL's selected library; never bind to the
// system opengl32.dll at import time when selecting an explicit Mesa DLL.
#define TRE_CORE_GL_FUNCTIONS(X) \
    X(BindTexture) \
    X(BlendFunc) \
    X(Clear) \
    X(ClearColor) \
    X(ColorMask) \
    X(CopyTexSubImage2D) \
    X(DeleteTextures) \
    X(DepthFunc) \
    X(DepthMask) \
    X(DepthRange) \
    X(Disable) \
    X(DrawArrays) \
    X(DrawBuffer) \
    X(DrawElements) \
    X(Enable) \
    X(Flush) \
    X(GenTextures) \
    X(GetError) \
    X(GetBooleanv) \
    X(GetIntegerv) \
    X(GetString) \
    X(GetTexLevelParameteriv) \
    X(IsEnabled) \
    X(PixelStorei) \
    X(PolygonMode) \
    X(ReadBuffer) \
    X(ReadPixels) \
    X(Scissor) \
    X(TexImage2D) \
    X(TexParameteri) \
    X(TexSubImage2D) \
    X(Viewport)
#endif

struct GLFunctions{
#define X(type,name) type name=nullptr;
    GL_FUNCTION_LIST(X)
#undef X
#ifdef TRE_EXPERIMENTAL_GLES30
    PFNGLTEXBUFFERPROC TexBuffer=nullptr;
#endif
    PFNGLGETQUERYOBJECTUI64VPROC GetQueryObjectui64v=nullptr; // optional GPU timing
#ifdef _WIN32
#define X(name) decltype(&::gl##name) Core##name=nullptr;
    TRE_CORE_GL_FUNCTIONS(X)
#undef X
#endif
};
GLFunctions gl;

void loadGLFunctions(){
    std::string missing;
#ifdef _WIN32
#define X(name) gl.Core##name=reinterpret_cast<decltype(gl.Core##name)>(SDL_GL_GetProcAddress("gl" #name)); if (!gl.Core##name) missing+=" gl" #name;
    TRE_CORE_GL_FUNCTIONS(X)
#undef X
#endif
#ifdef TRE_WEB_EXPERIMENT
#define X(type,name) gl.name=::gl##name;
#else
#define X(type,name) gl.name=reinterpret_cast<type>(SDL_GL_GetProcAddress("gl" #name)); if (!gl.name) missing+=" gl" #name;
#endif
    GL_FUNCTION_LIST(X)
#undef X
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_GLES_BACKEND)
    gl.GetQueryObjectui64v=nullptr;
#else
    gl.GetQueryObjectui64v=reinterpret_cast<PFNGLGETQUERYOBJECTUI64VPROC>(
        SDL_GL_GetProcAddress("glGetQueryObjectui64v"));
#endif
#ifdef TRE_GLES_BACKEND
    if (!missing.empty()) throw std::runtime_error("TRE GLES missing required functions:"+missing);
#else
    if (!missing.empty()) throw std::runtime_error("TRE start() requires OpenGL 3.3 core. "
        "Install a compatible graphics driver or choose another GPU before start(). Missing:"+missing);
#endif
}

#ifdef _WIN32
#define glBindTexture ::gl.CoreBindTexture
#define glBlendFunc ::gl.CoreBlendFunc
#define glClear ::gl.CoreClear
#define glClearColor ::gl.CoreClearColor
#define glColorMask ::gl.CoreColorMask
#define glCopyTexSubImage2D ::gl.CoreCopyTexSubImage2D
#define glDeleteTextures ::gl.CoreDeleteTextures
#define glDepthFunc ::gl.CoreDepthFunc
#define glDepthMask ::gl.CoreDepthMask
#define glDepthRange ::gl.CoreDepthRange
#define glDisable ::gl.CoreDisable
#define glDrawArrays ::gl.CoreDrawArrays
#define glDrawBuffer ::gl.CoreDrawBuffer
#define glDrawElements ::gl.CoreDrawElements
#define glEnable ::gl.CoreEnable
#define glFlush ::gl.CoreFlush
#define glGenTextures ::gl.CoreGenTextures
#define glGetError ::gl.CoreGetError
#define glGetBooleanv ::gl.CoreGetBooleanv
#define glGetIntegerv ::gl.CoreGetIntegerv
#define glGetString ::gl.CoreGetString
#define glGetTexLevelParameteriv ::gl.CoreGetTexLevelParameteriv
#define glIsEnabled ::gl.CoreIsEnabled
#define glPixelStorei ::gl.CorePixelStorei
#define glPolygonMode ::gl.CorePolygonMode
#define glReadBuffer ::gl.CoreReadBuffer
#define glReadPixels ::gl.CoreReadPixels
#define glScissor ::gl.CoreScissor
#define glTexImage2D ::gl.CoreTexImage2D
#define glTexParameteri ::gl.CoreTexParameteri
#define glTexSubImage2D ::gl.CoreTexSubImage2D
#define glViewport ::gl.CoreViewport
#endif

#include "src/GLCapabilities.h"

//A mesh that lives in the GPU memory
//  VBO (vertex buffer):  the vertices, VERTEX_FLOATS floats each: x, y, z, u, v
//  EBO (element buffer): the vertex indices of every triangle (3 per triangle), so shared vertices are stored once
//  VAO (vertex array):   remembers how the VBO is read (which floats are the position and which are the uv) and which EBO goes with it
constexpr int VERTEX_FLOATS = blue::MeshData::stride;
namespace phys = blue::physics;
namespace anim = blue::anim;
// GL names may be recycled. Revisions identify immutable snapshots without
// retaining textures or buffers in the shadow cache.
std::uint64_t nextRevision=0;
struct Mesh{
    // Ordinary models keep no CPU mesh. Identical static clones share the
    // collider until the last participating body releases it.
    std::weak_ptr<const phys::TriangleMesh> collisionSource;
    std::uint64_t collisionRevision=0;
    std::shared_ptr<const blue::MeshData> raySource;
    std::uint64_t rayRevision=0;
    std::uint64_t revision=0;
    phys::Bounds bounds;
    GLuint vao=0, vbo=0, ebo=0, normals=0, skinStream=0;
    bool instanced=false;
    GLsizei indexCount=0;
    std::size_t vertexCount=0;
};

//Model submission data. Animation state belongs to the live instance.
struct Batch {
    std::uint32_t first, count;
    GLuint texture;
    std::array<float, 4> color;
    GLuint normalMap=0;
};

using Color = std::array<double,3>;

// Build diagnostics only on a failed conversion. Keep the normal path in C++
// and preserve Python exception categories for callers that handle errors.
template<class T>
T argument(py::handle value,const char* parameter,const char* expected) {
    T result;
    if (py::try_cast(value,result)) return result;
    std::string msg=std::string("TRE ")+parameter+" expects "+expected+". Received "+
        py::cast<std::string>(value.type().attr("__name__"));
    if (PyList_CheckExact(value.ptr()) || PyTuple_CheckExact(value.ptr()))
        msg+=" with "+std::to_string(py::len(value))+" items";
    throw py::type_error((msg+".").c_str());
}

auto vectorTuple(const Color& rgb) {
    return std::make_tuple(rgb[0], rgb[1], rgb[2]);
}

Color checkColor(const Color& rgb) {
    for (int i=0; i<3; ++i)
        if (!(rgb[i]>=0 && rgb[i]<=255))
            throw py::value_error(("TRE color["+std::to_string(i)+"] must be between 0 and 255. Received "+std::to_string(rgb[i])+".").c_str());
    return rgb;
}

template<std::size_t N>
std::array<double,N> finiteValues(std::array<double,N> v,const char* field="coordinates") {
    for (std::size_t i=0;i<N;++i) if (!std::isfinite(v[i]))
        throw py::value_error((std::string("TRE ")+field+"["+std::to_string(i)+"] must be finite. Check for NaN or infinity.").c_str());
    return v;
}
blue::Pixel hudPixels(blue::Pixel p,bool size=false) {
    for (double v:p)
        if (!std::isfinite(v) || std::abs(v)>std::numeric_limits<float>::max() || (size && v<0))
            throw py::value_error(size ? "TRE HUD dimensions must be finite, nonnegative pixel values." : "TRE HUD coordinates must be finite pixel values.");
    return p;
}
float hudOpacity(double value) {
    if (!std::isfinite(value)) throw py::value_error("HUD opacity must be finite");
    return float(std::clamp(value,0.,1.));
}

struct Canvas;
struct MaterialSet {
    std::shared_ptr<Canvas> source;
    std::shared_ptr<MaterialSet> backing; // extracted ranges retain the original GL texture owner
    std::uint64_t revision=++nextRevision;
    std::vector<Batch> batches;
    std::vector<GLuint> textures;
    bool tiles=false;
    bool binaryAlpha=false; // Verified static RGBA texture on a built-in mesh.
    ~MaterialSet();
};
struct GpuPose {
    GLuint texture=0,buffer=0;
    phys::Bounds bounds;
    std::uint64_t revision=0;
    bool pending=false;
    void upload(const anim::SkinBinding& layout);
    ~GpuPose();
};
struct RenderStats {
    std::uint64_t cameraPasses=0,draws3D=0,instancedDraws=0,instances=0,hudDraws=0,hudItems=0;
    std::uint64_t shadowPixels=0,shadowDraws=0;
    std::uint64_t gpuPoses=0,cpuPoses=0,poseBytes=0;
    std::uint64_t visibleModels=0,culledModels=0,triangles=0,staticUploads=0,collisionChecks=0;
    int objectLights=0;
    double cpuMs=0,gpuMs=0,upscaleMs=0,intermediateSwapMs=0,lightingMs=0,rayTracingMs=0;
    int culledLights=0,interpolatedFrames=0,historyResets=0,motionPasses=0,temporalFrames=0;
    double frameGenGpuMs=-1;
    int motionObjects=0,parallelSorts=0,genQuality=-1;
    double frameGenMs=0,framePacingMs=0,scriptMs=0;
    int skippedFrames=0;
    unsigned textureBreaks=0,stateBreaks=0,capacityBreaks=0;
} stats,lastStats;
std::atomic<double> networkMs{0};
struct MeasureStage {
    double& ms;
    std::chrono::steady_clock::time_point start=std::chrono::steady_clock::now();
    ~MeasureStage(){ms+=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();}
};
#include "src/Metrics.h"
#include "src/GenerationTimer.h"
#include "src/ProgramCache.h"
namespace stella {
using Clip = std::array<float,16>;
struct Options {
    bool active=false,hdr=false,taa=false,adaptive=true;
    float ao=0,reflection=0,exposure=1;
    int phase=0;
    std::unordered_map<std::uint64_t,Clip> before,now;
} options;
bool collecting=false;
int threads=1;

}
struct LodList;
bool defaultCast=true,sortMaterials=false,profileOverlay=false,profileActive=false,profileRays=false;
std::optional<bool> defaultAlpha;
blue::StallTrace stallTrace;
#ifdef TRE_WEB_EXPERIMENT
bool gpuSkinning=false,instancing=true,hudBatching=false;
#else
bool gpuSkinning=true,instancing=true,hudBatching=false;
#endif
std::size_t maxSkinSlots=0;
GLuint modelStream=0,hudStream=0;
struct Model_set : phys::Transform {
    std::shared_ptr<GpuPose> skin;
    std::shared_ptr<Mesh> mesh;
    Color color{255,255,255};
    std::shared_ptr<MaterialSet> material=std::make_shared<MaterialSet>();
    std::optional<bool> smooth;
    bool lit=true, castShadow=true, receiveShadow=true;
    bool transparent=false; //true = the alpha channel of the texture is used (transparent pixels), false = alpha is ignored
    double distanceLimit=INFINITY,shadowLimit=INFINITY;
    int shadowQuality=-1, facingMode=0;
    float cutoff=-1,opacity=1;
    float specular=-1,shininess=-1,emission=0,reflectivity=-1;
    std::array<float,3> surface{-1,.5f,1},irradiance{};
    std::uint64_t motionId=0;
    bool overrideDiffuse=false,overrideNormal=false;
    std::uint64_t mapRevision=0;
    std::shared_ptr<Canvas> diffuseOverride,normalOverride,orm;
    const std::shared_ptr<Canvas>& source() const {
        return overrideDiffuse?diffuseOverride:material->source;
    }
    bool additive=false,blend=false,ordered=false;
    std::array<float,4> uv{0,0,1,1};
    std::shared_ptr<LodList> lods;
    std::shared_ptr<metrics::Occlusion> occlusion;
    bool blank=false;       //plane created with neither .obj nor texture: with transparent=true it is not drawn at all

};

struct LodList {std::vector<std::pair<double,Model_set>> levels;};
//In case these ever changes
const double pi_val=3.141592653589793;
const double mul_color=0.003921569;

//Engine state (everything the python script controls through the "tre" module)
int w_x=1600;
int w_y=800;
SDL_Window* g_window=nullptr;
SDL_GLContext g_context=nullptr;
#ifdef __ANDROID__
bool androidBackground=false,androidResumeFrame=false,androidContextLost=false;
#endif
bool offscreenCaptureActive=false,offscreenAlphaCapture=false;
bool offscreenOnly=false;
namespace stella { bool advanced(){return options.active && !offscreenCaptureActive;} }
void requirePresentedWindow(const char* operation){
    if(offscreenOnly)
        throw std::runtime_error(std::string("TRE ")+operation+" is not available in startOffscreen() mode.");
}
bool pacingSwap=false;
struct SwapWait {
    SwapWait(){pacingSwap=true;}
    ~SwapWait(){pacingSwap=false;}
};
void requireWindowView(const char* operation){
    if(pacingSwap)
        throw std::runtime_error(std::string("TRE ")+operation+" cannot modify a window during presentation.");
    if(offscreenCaptureActive)
        throw std::runtime_error(std::string("TRE ")+operation+" is not available during offscreen capture.");
}
// Disabled by default. Only an explicit project policy relaxes GPU requests.
bool allowCompatibility=false;
int compatShadowLimit=0;
bool g_glAlive=false;                  //true while the OpenGL context exists
float g_shade[3]={1.0f,1.0f,1.0f};     //global shade color
bool g_wireframe=false;
std::array<double,3> g_windowColor={0.0,0.0,0.0}; //background color (0-255), changed with windowColor
enum class FrameStage { Pending, Cleared, Drawing };
FrameStage g_frameStage=FrameStage::Pending;
blue::Window win;
#include "src/RenderTargets.h"
void GpuPose::upload(const anim::SkinBinding& layout) {
    bool first=!buffer;
    if (first) gl.GenBuffers(1,&buffer);
    gl.BindBuffer(GL_TEXTURE_BUFFER,buffer);
    auto bytes=layout.palette.size()*sizeof(anim::SkinMatrix);
    gl.BufferData(GL_TEXTURE_BUFFER,GLsizeiptr(bytes),layout.palette.data(),GL_STREAM_DRAW);
    gl.BindBuffer(GL_TEXTURE_BUFFER,0);
    if (first) {
        glGenTextures(1,&texture);
        gl.ActiveTexture(GL_TEXTURE5);
        glBindTexture(GL_TEXTURE_BUFFER,texture);
        gl.TexBuffer(GL_TEXTURE_BUFFER,GL_RGBA32F,buffer);
        glBindTexture(GL_TEXTURE_BUFFER,0);
        gl.ActiveTexture(GL_TEXTURE0);
    }
    if (glGetError()!=GL_NO_ERROR) throw std::runtime_error("Could not upload skin palette");
    ++stats.gpuPoses;
    stats.poseBytes+=bytes;
    pending=false;
}
GpuPose::~GpuPose() {
    if (g_glAlive && texture) releaseTextures(1,&texture);
    if (g_glAlive && buffer) gl.DeleteBuffers(1,&buffer);
}
MaterialSet::~MaterialSet() {
    if (g_glAlive && !textures.empty()) releaseTextures(GLsizei(textures.size()),textures.data());
}

//Clears the screen with the window color. The python script never has to do it: it happens by itself once per frame,
//at the first render() of the frame (or at flip() if nothing was drawn, so the window still shows its color).
//A frame ends with flip(). The polygon mode of setWireframe is also applied here, so it changes at the start of a frame
void pruneHudShaders();
void clearFrame(){
    if (g_frameStage!=FrameStage::Pending) return;
    pruneHudShaders();
    blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Clear);
    metrics::clock.begin();
    effects::begin();
    bindScene();
    if(stella::advanced() && sceneTarget.motion && effects::frame.stage!=effects::Frame::Capturing){
        GLenum aux[]={GL_NONE,GL_NONE,GL_COLOR_ATTACHMENT2};
        gl.DrawBuffers(3,aux);
        glClearColor(0,0,0,0);
        glClear(GL_COLOR_BUFFER_BIT);
        GLenum normal=GL_COLOR_ATTACHMENT0;
        gl.DrawBuffers(1,&normal);
    }
    if(offscreenAlphaCapture)glClearColor(0,0,0,0);
    else glClearColor((float)(g_windowColor[0]*mul_color),(float)(g_windowColor[1]*mul_color),(float)(g_windowColor[2]*mul_color),1.0f);
    glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
    g_frameStage=FrameStage::Cleared;
}
void beginFrame(bool hud=false){
    if (g_frameStage==FrameStage::Pending) clearFrame();
    if (effects::frame.stage==effects::Frame::Preview && (!hud || effects::frame.settings.includeHud)) {
        effects::frame.stage=effects::Frame::Capturing;
        bindScene();
    }
    g_frameStage=FrameStage::Drawing;
}

//---------------- Angles ----------------
//Every angle of the engine goes from 0 to 360 degrees. An angle that is given must be inside that range (360 is the same as 0),
//otherwise it is an error, and an angle that is read is always inside it too (so -30 is read as 330).
//For a negative angle use 360 - x, or x % 360 in python.
//The values of rotate() are NOT angles: they are how much to turn (a speed). They can be negative (turn to the other side)
//and bigger than 360 (more than a full turn), and it is the result that stays from 0 to 360
double wrapAngle(double degrees){
    //(floor instead of fmod: the fmod of glibc 2.38 would make the .so need that glibc version or newer)
    double r=degrees-360.0*std::floor(degrees/360.0);
    return r>=360.0?0.0:r; //a tiny negative angle can round up to exactly 360
}
double checkAngle(double degrees,const std::string& what){
    if (!std::isfinite(degrees) || degrees<0.0 || degrees>360.0){
        std::ostringstream msg;
        msg<<what<<" must be a number from 0 to 360 degrees (got "<<degrees<<"). For a negative angle use 360 - x, or x % 360";
        throw py::value_error(msg.str().c_str());
    }
    return degrees>=360.0?0.0:degrees; //360 is the same as 0
}

//How much to turn in rotate(): any finite number. nan and inf are errors because they would ruin the angle
double checkTurn(double degrees,const std::string& what){
    if (!std::isfinite(degrees)){
        std::ostringstream msg;
        msg<<what<<" must be a finite number (got "<<degrees<<")";
        throw py::value_error(msg.str().c_str());
    }
    return degrees;
}

//Rotation of a model: the three angles are checked before any of them is changed
void setModelRotation(phys::Transform& d,double x,double y,double z){
    const double v[3]={checkAngle(x,"rotation x"),checkAngle(y,"rotation y"),checkAngle(z,"rotation z")};
    for (int i=0; i<3; i++) d.rot[i]=(float)v[i];
}
void addModelRotation(phys::Transform& d,double x,double y,double z){
    const double v[3]={checkTurn(x,"rotate x"),checkTurn(y,"rotate y"),checkTurn(z,"rotate z")};
    for (int i=0; i<3; i++) d.rot[i]=(float)wrapAngle(d.rot[i]+wrapAngle(v[i])); //the turn is reduced first, so a huge value is still exact
}

//Camera that the python script moves. Each window stores its own link and
//Euler view state. Model targets are weak so closing a view never owns models.
class Model;
struct CameraLink {
    enum Mode { Keep, Copy, Face };
    std::weak_ptr<Model> target;
    Mode mode=Keep;
    double distance=0,yaw=0,pitch=0;
    std::array<float,3> control{};
};
struct Camera{
    static constexpr double nearPlane=0.1,defaultRenderDepth=5000.0;
    std::array<double,3> pos={0.0,0.0,5.0}; //x, y, z (starts away from the origin)
    float yaw=0.0f;    //horizontal rotation (degrees)
    float pitch=0.0f;  //vertical rotation (degrees)
    float roll=0.0f;   //roll about the camera's local view axis
    bool freeRotation=false;
    std::optional<CameraLink> link;
    float fov=60.0f, zoom=1.0f;
    effects::Settings effects;
    double renderDepth=defaultRenderDepth;
    bool dirty=true;   //the projection must be rebuilt (fov, depth or size changed)

    void follow();
    void attach(py::handle target,double distance,double y,double p,const std::string& mode);
    std::array<float,3> controls() const {
        if (link && link->mode!=CameraLink::Keep) return link->control;
        return {yaw,pitch,roll};
    }
    void setControls(std::array<float,3> v) {
        if (link && link->mode!=CameraLink::Keep) link->control=v;
        else { yaw=v[0]; pitch=v[1]; roll=v[2]; }
        follow();
    }
    static float limitedPitch(double p) {
        return float(std::max(-89.,std::min(89.,p)));
    }
    void setPitch(double p) {
        auto v=controls();
        v[1]=freeRotation?float(wrapAngle(p)):limitedPitch(p);
        setControls(v);
    }
    void setYaw(double y) {
        auto v=controls(); v[0]=float(wrapAngle(y)); setControls(v);
    }
    using Angles=std::array<float,3>;
    using Basis=std::array<phys::Vec,3>;
    // Camera-to-world basis: Ry(-yaw) Rx(-pitch) Rz(-roll).
    // Compose in double precision so incremental turns stay valid even at the poles.
    static Basis basis(Angles v) {
        const double y=v[0]*pi_val/180.,p=v[1]*pi_val/180.,r=v[2]*pi_val/180.;
        const double cy=std::cos(y),sy=std::sin(y),cp=std::cos(p),sp=std::sin(p),
                     cr=std::cos(r),sr=std::sin(r);
        const phys::Vec right{cy,0,sy},up{sy*sp,cp,-cy*sp};
        Basis a{right,up,phys::Vec{-sy*cp,sp,cy*cp}};
        for (int i=0;i<3;++i) {
            a[0][i]=cr*right[i]-sr*up[i];
            a[1][i]=sr*right[i]+cr*up[i];
        }
        return a;
    }
    static Angles orientation(const Basis& a,Angles hint) {
        const double h=std::hypot(a[2][0],a[2][2]);
        const auto deg=[](double v){return float(wrapAngle(v*180/pi_val));};
        Angles v{};
        v[1]=deg(std::atan2(a[2][1],h));
        // At a pole yaw and roll are coupled; retain the reference heading
        // and solve roll instead of dropping it or losing a degree of freedom.
        if (h<1e-10) {
            v[0]=hint[0];
            const double y=v[0]*pi_val/180.,cy=std::cos(y),sy=std::sin(y);
            const double x=cy*a[0][0]+sy*a[0][2];
            const double z=-sy*a[0][0]+cy*a[0][2];
            v[2]=deg(std::atan2(a[2][1]*z,x));
            return v;
        }
        v[0]=deg(-std::atan2(a[2][0],a[2][2]));
        v[2]=deg(-std::atan2(a[0][1],a[1][1]));
        // Both Euler triples encode the same orientation. Choose the one
        // closest to the accumulated angles to keep full pitch turns readable.
        Angles other{float(wrapAngle(v[0]+180.)),float(wrapAngle(180.-v[1])),
                     float(wrapAngle(v[2]+180.))};
        auto cost=[&](Angles x){
            double sum=0;
            for (int i=0;i<3;++i) {
                double d=std::remainder(double(x[i])-hint[i],360.);
                sum+=d*d;
            }
            return sum;
        };
        return cost(other)<cost(v)?other:v;
    }
    void rotate(double dyaw,double dpitch,double droll,bool free) {
        if (!free && droll!=0) throw py::value_error("TRE camera.rotate() roll requires free=True.");
        auto v=controls();
        if (free) {
            const Angles delta{float(wrapAngle(dyaw)),float(wrapAngle(dpitch)),float(wrapAngle(droll))};
            Angles hint{};
            for (int i=0;i<3;++i) hint[i]=float(wrapAngle(v[i]+double(delta[i])));
            // For simple turns the Euler addition is already the exact
            // local composition; keep this common case inexpensive.
            if ((delta[0]==0 && delta[1]==0) ||
                (v[2]==0 && (delta[0]==0 || v[1]==0))) v=hint;
            else {
                const auto frame=basis(v);
                auto a=basis(delta);
                for (auto& axis:a) {
                    const auto local=axis;
                    for (int i=0;i<3;++i)
                        axis[i]=frame[0][i]*local[0]+frame[1][i]*local[1]+frame[2][i]*local[2];
                }
                v=orientation(a,hint);
            }
        } else {
            if (freeRotation && v[1]>180) v[1]-=360;
            v[0]=float(wrapAngle(v[0]+wrapAngle(dyaw)));
            v[1]=limitedPitch(v[1]+std::max(-360.,std::min(360.,dpitch)));
            v[2]=0;
        }
        freeRotation=free;
        setControls(v);
    }
};
Camera g_camera;
#include "src/Attachment.h"
std::array<double,2> cameraShake{};

// Angles are relative to the caller's local frame. Match camera controls
// (+yaw right, +pitch down) and model.move(z=-distance). Scale is irrelevant.
phys::Vec offsetPoint(const phys::Transform& frame,double d,double y,double p) {
    if (!std::isfinite(d) || !std::isfinite(y) || !std::isfinite(p))
        throw py::value_error("TRE attachTo() needs finite distance, yaw and pitch.");
    phys::Vec local{0,0,-d};
    if (y!=0 || p!=0) {
        const double h=std::remainder(y,360.)*(pi_val/180.);
        const double v=std::remainder(p,360.)*(pi_val/180.);
        const double flat=d*std::cos(v);
        local={flat*std::sin(h),-d*std::sin(v),-flat*std::cos(h)};
    }
    auto world=frame.toWorld(local);
    for (int i=0;i<3;++i) world[i]+=frame.pos[i];
    return finiteValues(world,"point() result");
}
auto pointAt(const phys::Transform& frame,py::handle distance,py::handle yaw,py::handle pitch) {
    auto number=[](py::handle value,const char* field) {
        if (py::isinstance<py::bool_>(value))
            throw py::type_error((std::string("TRE ")+field+" needs a number, received bool.").c_str());
        double n=argument<double>(value,field,"a number");
        if (!std::isfinite(n))
            throw py::value_error((std::string("TRE ")+field+" must be finite.").c_str());
        return n;
    };
    const double d=number(distance,"point().distance");
    const double y=number(yaw,"point().yaw"),p=number(pitch,"point().pitch");
    return vectorTuple(offsetPoint(frame,d,y,p));
}

//4x4 matrix in doubles, in the column order OpenGL uses: m[column*4+row]. It starts as the identity.
//The matrices are built in doubles on the CPU (once per model) and converted to float only to be sent to the GPU
struct Mat4{
    double m[16];
    Mat4(){ for (int i=0; i<16; i++) m[i]=(i%5==0)?1.0:0.0; }
    Mat4 operator*(const Mat4& b) const{
        Mat4 r;
        for (int c=0; c<4; c++) for (int row=0; row<4; row++){
            double sum=0.0;
            for (int k=0; k<4; k++) sum+=m[k*4+row]*b.m[c*4+k];
            r.m[c*4+row]=sum;
        }
        return r;
    }
};
Mat4 matScale(double x,double y,double z){ Mat4 r; r.m[0]=x; r.m[5]=y; r.m[10]=z; return r; }
Mat4 matRotX(double deg){ double a=deg*pi_val/180.0, c=cos(a), s=sin(a); Mat4 r; r.m[5]=c; r.m[9]=-s; r.m[6]=s; r.m[10]=c; return r; }
Mat4 matRotY(double deg){ double a=deg*pi_val/180.0, c=cos(a), s=sin(a); Mat4 r; r.m[0]=c; r.m[8]=s; r.m[2]=-s; r.m[10]=c; return r; }
Mat4 matRotZView(double deg){ double a=deg*pi_val/180.0,c=cos(a),s=sin(a); Mat4 r; r.m[0]=c;r.m[4]=-s;r.m[1]=s;r.m[5]=c;return r; }
Mat4 g_proj; //perspective projection (rebuilt by applyProjection when the fov changes)

//Copies a mesh to the GPU: VBO + EBO, and a VAO that describes how to read them. Needs the OpenGL context
//vertexFloats = number of floats in vertexData (VERTEX_FLOATS per vertex), indexCount = number of indices (3 per triangle)
void destroyMesh(Mesh& mesh){
    if (mesh.skinStream) gl.DeleteBuffers(1,&mesh.skinStream);
    if (mesh.normals) gl.DeleteBuffers(1,&mesh.normals);
    if (mesh.ebo!=0) gl.DeleteBuffers(1,&mesh.ebo);
    if (mesh.vbo!=0) gl.DeleteBuffers(1,&mesh.vbo);
    if (mesh.vao!=0) gl.DeleteVertexArrays(1,&mesh.vao);
    mesh=Mesh();
}

bool uploadMesh(Mesh& mesh,const float* vertexData,size_t vertexFloats,const uint32_t* indices,size_t indexCount){
    while (glGetError()!=GL_NO_ERROR){} //forget old errors, so only the ones from this upload are checked
    destroyMesh(mesh);
    gl.GenVertexArrays(1,&mesh.vao);
    gl.GenBuffers(1,&mesh.vbo);
    gl.GenBuffers(1,&mesh.ebo);

    gl.BindVertexArray(mesh.vao); //everything below is recorded in this VAO

    gl.BindBuffer(GL_ARRAY_BUFFER,mesh.vbo);
    gl.BufferData(GL_ARRAY_BUFFER,(GLsizeiptr)(vertexFloats*sizeof(float)),vertexData,GL_STATIC_DRAW);

    gl.BindBuffer(GL_ELEMENT_ARRAY_BUFFER,mesh.ebo); //the VAO remembers which EBO is bound
    gl.BufferData(GL_ELEMENT_ARRAY_BUFFER,(GLsizeiptr)(indexCount*sizeof(uint32_t)),indices,GL_STATIC_DRAW);

    const GLsizei stride=(GLsizei)(VERTEX_FLOATS*sizeof(float));
    gl.EnableVertexAttribArray(0); //location 0 of the vertex shader: position (x,y,z)
    gl.VertexAttribPointer(0,3,GL_FLOAT,GL_FALSE,stride,(const void*)0);
    gl.EnableVertexAttribArray(1); //location 1: texture coordinate (u,v)
    gl.VertexAttribPointer(1,2,GL_FLOAT,GL_FALSE,stride,(const void*)(3*sizeof(float)));

    gl.BindVertexArray(0);
    gl.BindBuffer(GL_ARRAY_BUFFER,0);

    mesh.indexCount=(GLsizei)indexCount;
    mesh.vertexCount=vertexFloats/VERTEX_FLOATS;
    if (glGetError()!=GL_NO_ERROR){ destroyMesh(mesh); return false; }
    return true;
}

#include "src/Shaders.h"

struct Pipeline{
    GLuint program=0;
    GLint previous=-1,temporal=-1,surface=-1,irradiance=-1,jitter=-1,useORM=-1;
    GLint uDepthRange=-1, uMVP=-1, uTex=-1, uUseTex=-1, uShade=-1, uSurfaceAlpha=-1, uAlphaRange=-1;

    GLint uLightTiles=-1,uTileScale=-1,uEmission=-1,uLightCount=-1,uLightPositions=-1,uLightPowers=-1,uLightAxes=-1;
    GLint uStatic=-1,uUVBase=-1,uUVScale=-1;
    GLint uInstanced=-1,uSkinned=-1,uShadowOffset=-1;
    GLint uPass,uLightView,uModel,uNormal,uUseNormal,uFilter,uSamples,uSun,uSky,uGround,uSpecular,uGloss,uNormalStrength,uExposure,uBias,uRadius,uStrength,uIndirect,uBounce;

    static GLuint compile(GLenum type,const char* source){
#ifdef TRE_GLES_BACKEND
        std::string es=glesShaderSource(source);
        source=es.c_str();
#endif
        GLuint shader=gl.CreateShader(type);
#ifdef TRE_WEB_EXPERIMENT
        auto converted=webShader(source);
        source=converted.c_str();
#endif
        gl.ShaderSource(shader,1,&source,nullptr);
        gl.CompileShader(shader);
        GLint ok=0;
        gl.GetShaderiv(shader,GL_COMPILE_STATUS,&ok);
        if (!ok){
            char log[2048]; GLsizei len=0;
            gl.GetShaderInfoLog(shader,sizeof(log),&len,log);
            gl.DeleteShader(shader);
            throw std::runtime_error(std::string(type==GL_VERTEX_SHADER?"Vertex":"Fragment")+" shader error: "+std::string(log,len));
        }
        return shader;
    }

    //Compiles and links a vertex shader and a fragment shader into a program (used by the 3D pipeline and by the HUD pipeline)
    static GLuint makeProgram(const char* vertexSource,const char* fragmentSource){
        binaries::Ticket ticket(vertexSource,fragmentSource);
        if(auto cached=ticket.load())return cached;
        GLuint vs=compile(GL_VERTEX_SHADER,vertexSource);
        GLuint fs=0;
        try{ fs=compile(GL_FRAGMENT_SHADER,fragmentSource); }
        catch(...){ gl.DeleteShader(vs); throw; }

        GLuint prog=gl.CreateProgram();
        gl.AttachShader(prog,vs);
        gl.AttachShader(prog,fs);
        ticket.before(prog);
        gl.LinkProgram(prog);
        gl.DeleteShader(vs); //the program keeps them until it is deleted
        gl.DeleteShader(fs);
        GLint ok=0;
        gl.GetProgramiv(prog,GL_LINK_STATUS,&ok);
        if (!ok){
            char log[2048]; GLsizei len=0;
            gl.GetProgramInfoLog(prog,sizeof(log),&len,log);
            gl.DeleteProgram(prog);
            throw std::runtime_error("Shader link error: "+std::string(log,len));
        }
        ticket.save(prog);
        return prog;
    }

    void build(bool opaque=false,bool extended=false){
        std::string vertex=VERTEX_SHADER_SRC, source=FRAGMENT_SHADER_SRC;
        if (opaque) source.insert(source.find('\n')+1,"#define OPAQUE\n");
        if (extended) {
            vertex.insert(vertex.find('\n')+1,"#define EXTENDED_DEPTH\n");
            source.insert(source.find('\n')+1,"#define EXTENDED_DEPTH\n");
        }
        program=makeProgram(vertex.c_str(),source.c_str());
        if (extended) uDepthRange=gl.GetUniformLocation(program,"uDepthRange");

        uStatic=gl.GetUniformLocation(program,"uStatic");
        uUVBase=gl.GetUniformLocation(program,"uUVBase");
        uUVScale=gl.GetUniformLocation(program,"uUVScale");
        useORM=gl.GetUniformLocation(program,"uUseORM");
        previous=gl.GetUniformLocation(program,"uPrevious");
        temporal=gl.GetUniformLocation(program,"uTemporal");
        surface=gl.GetUniformLocation(program,"uSurface");
        irradiance=gl.GetUniformLocation(program,"uIrradiance");
        jitter=gl.GetUniformLocation(program,"uJitter");
        uMVP=gl.GetUniformLocation(program,"uMVP");
        uTex=gl.GetUniformLocation(program,"uTex");
        uUseTex=gl.GetUniformLocation(program,"uUseTex");
        uShade=gl.GetUniformLocation(program,"uShade");
        uSurfaceAlpha=gl.GetUniformLocation(program,"uSurfaceAlpha");
        uAlphaRange=gl.GetUniformLocation(program,"uAlphaRange");

        gl.UseProgram(program);
        gl.Uniform1i(uTex,0);
        if(useORM>=0)gl.Uniform1i(gl.GetUniformLocation(program,"uORM"),6);
        gl.Uniform1i(gl.GetUniformLocation(program,"uNormals"),1);
        gl.Uniform1i(gl.GetUniformLocation(program,"uDepth"),2);
        gl.Uniform1i(gl.GetUniformLocation(program,"uFlux"),3);
        gl.Uniform1i(gl.GetUniformLocation(program,"uFacing"),4);
        gl.Uniform1i(gl.GetUniformLocation(program,"uPalette"),5);
        uInstanced=gl.GetUniformLocation(program,"uInstanced");
        uSkinned=gl.GetUniformLocation(program,"uSkinned");
        uPass=gl.GetUniformLocation(program,"uPass");
        uLightView=gl.GetUniformLocation(program,"uLightView");
        uShadowOffset=gl.GetUniformLocation(program,"uShadowOffset");
        uModel=gl.GetUniformLocation(program,"uModel");
        uNormal=gl.GetUniformLocation(program,"uNormal");
        uUseNormal=gl.GetUniformLocation(program,"uUseNormal");
        uSamples=gl.GetUniformLocation(program,"uSamples");
        uFilter=gl.GetUniformLocation(program,"uFilter");
        uEmission=gl.GetUniformLocation(program,"uEmission");
        uLightTiles=gl.GetUniformLocation(program,"uLightTiles[0]");
        uTileScale=gl.GetUniformLocation(program,"uTileScale");
        uLightCount=gl.GetUniformLocation(program,"uLightCount");
        uLightPositions=gl.GetUniformLocation(program,"uLightPositions[0]");
        uLightPowers=gl.GetUniformLocation(program,"uLightPowers[0]");
        uLightAxes=gl.GetUniformLocation(program,"uLightAxes[0]");
        uSun=gl.GetUniformLocation(program,"uSun");
        uSky=gl.GetUniformLocation(program,"uSky");
        uGround=gl.GetUniformLocation(program,"uGround");
        uSpecular=gl.GetUniformLocation(program,"uSpecular");
        uGloss=gl.GetUniformLocation(program,"uGloss");
        uNormalStrength=gl.GetUniformLocation(program,"uNormalStrength");
        uExposure=gl.GetUniformLocation(program,"uExposure");
        uBias=gl.GetUniformLocation(program,"uBias");
        uRadius=gl.GetUniformLocation(program,"uRadius");
        uStrength=gl.GetUniformLocation(program,"uStrength");
        uIndirect=gl.GetUniformLocation(program,"uIndirect");
        uBounce=gl.GetUniformLocation(program,"uBounce");
    }

    void use(){ gl.UseProgram(program); }
    void destroy(){ if (program!=0 && g_context) gl.DeleteProgram(program); program=0; }
};
Pipeline g_pipeline,g_opaque,g_extended,g_extendedOpaque;

//The HUD pipeline: draws 2D images over the screen. It is separate from the 3D pipeline because a HUD is not a 3D model:
//The CPU supplies the center after pivot rotation. The vertex shader transforms
//the four shared corners in pixels before converting them to OpenGL coordinates.
const char* HUD_VERTEX_SHADER_SRC=R"GLSL(#version 330 core
layout(location=1) in vec2 aCorner; //corner of the image: (0,0) = top-left, (1,1) = bottom-right
#ifdef BATCHED
layout(location=2) in vec4 aRect;
layout(location=3) in vec4 aRotationFlags;
layout(location=4) in vec4 aColor;
layout(location=5) in vec4 aCorners;
layout(location=6) in vec2 aLast;
layout(location=7) in vec4 aUVRect;
flat out vec2 uSize;
flat out int uShape, uUseAlpha;
flat out vec3 uTint;
flat out float uOpacity;
flat out vec2 uCorners[3];
#else
uniform vec2 uCenter; //transformed center in window pixels, Y down
uniform vec2 uSize;   //size in pixels
uniform int uShape;
uniform vec2 uRot;    //cosine and sine of the rotation (counterclockwise) around the center of the image
#endif
uniform vec2 uScreen; //size of the window in pixels
out vec2 vUV;
#ifdef MASKED
out vec2 vMaskUV;
#endif
void main(){
#ifdef BATCHED
    vec2 uCenter=aRect.xy, uRot=aRotationFlags.xy;
    uSize=aRect.zw;
    uShape=int(aRotationFlags.z);
    uUseAlpha=int(aRotationFlags.w);
    uTint=aColor.xyz;
    uOpacity=aColor.w;
    uCorners[0]=aCorners.xy;
    uCorners[1]=aCorners.zw;
    uCorners[2]=aLast;
#endif
    // Include a one-pixel fringe for antialiasing polygon and stroke boundaries.
    float pad=(uShape==1 || uShape==3 || uShape>=5) ? 1.0 : 0.0;
    vec2 local=(aCorner-0.5)*(uSize+2.0*pad);
    vec2 turned=vec2(local.x*uRot.x+local.y*uRot.y, local.y*uRot.x-local.x*uRot.y); //counterclockwise on a screen where y goes down
    vec2 pixel=uCenter+turned;
    gl_Position=vec4(pixel.x/uScreen.x*2.0-1.0, 1.0-pixel.y/uScreen.y*2.0, 0.0, 1.0);
    vUV=aCorner+(2.0*aCorner-1.0)*pad/uSize;
#ifdef MASKED
    vMaskUV=vUV;
#endif
#ifdef BATCHED
    vUV=aUVRect.xy+vUV*aUVRect.zw;
#endif
}
)GLSL";

const char* HUD_FRAGMENT_SHADER_SRC=R"GLSL(#version 330 core
in vec2 vUV;
uniform sampler2D uTex;
#ifdef MASKED
in vec2 vMaskUV;
uniform sampler2D uMask;
uniform vec4 uMaskRect;
uniform int uMaskMode;
#endif
#ifdef BATCHED
flat in float uOpacity;
flat in int uUseAlpha, uShape;
flat in vec3 uTint;
flat in vec2 uSize;
flat in vec2 uCorners[3];
#else
uniform float uOpacity; //0..1, multiplies the alpha
uniform int uUseAlpha;
uniform int uShape; // blue::HudShape, 0 selects an image
uniform vec3 uTint;
uniform vec2 uSize;
uniform vec2 uCorners[3]; // normalized within the polygon bounds
#endif
out vec4 FragColor;
#ifdef CUSTOM_HUD
uniform vec4 uHudParams;
vec4 hudColor(vec4 color, vec2 uv, vec4 params);
#endif

float cross2(vec2 a, vec2 b) {
    return a.x*b.y-a.y*b.x;
}
float edgeDistance(vec2 a, vec2 b, vec2 p) {
    return cross2(b-a,p-a)/max(length(b-a),0.00001);
}

// Work in local pixels to preserve line width and circular caps after rotation.
float coverage(){
    float d;
    float minimumWidth=1.0;
    if (uShape==3) {
        vec2 a=uCorners[0]*uSize, b=uCorners[1]*uSize, c=uCorners[2]*uSize;
        vec2 p=vUV*uSize;
        float side=-sign(cross2(b-a,c-a));
        if (side==0.0) return 0.0;
        d=max(side*edgeDistance(a,b,p),max(side*edgeDistance(b,c,p),side*edgeDistance(c,a,p)));
    } else if (uShape==1 || uShape==5 || uShape==6) {
        // Squares and lines have straight edges. Capsules use round ends.
        float radius=uShape==6 ? 0.5*min(uSize.x,uSize.y) : 0.0;
        vec2 q=abs((vUV-0.5)*uSize)-0.5*uSize+radius;
        d=length(max(q,vec2(0)))+min(max(q.x,q.y),0.0)-radius;
    } else {
        minimumWidth=0.00001;
        float r=length(vUV*2.0-1.0);
        d=uShape==4 ? max(r-1.0,0.68-r) : r-1.0;
    }
    return clamp(0.5-d/max(fwidth(d),minimumWidth),0.0,1.0);
}
void main(){
    if (uShape==0) {
        vec4 color=texture(uTex,vUV);
        FragColor=vec4(color.rgb*uTint,(uUseAlpha!=0?color.a:1.0)*uOpacity);
    } else {
        FragColor=vec4(uTint,coverage()*uOpacity);
    }
#ifdef CUSTOM_HUD
    FragColor=clamp(hudColor(FragColor,clamp(vMaskUV,vec2(0),vec2(1)),uHudParams),0.0,1.0);
#endif
#ifdef MASKED
#ifdef CUSTOM_HUD
    if(uMaskMode!=0){
#endif
    vec4 sampleMask=texture(uMask,uMaskRect.xy+clamp(vMaskUV,vec2(0),vec2(1))*uMaskRect.zw);
    float mask=(uMaskMode==1 || uMaskMode==3) ? sampleMask.a : dot(sampleMask.rgb,vec3(0.2126,0.7152,0.0722));
    if(uMaskMode>=3)mask=1.0-mask;
    FragColor.a*=mask;
#ifdef CUSTOM_HUD
    }
#endif
#endif
}
)GLSL";

struct HudPipeline{
    GLuint program=0;
    GLint uCenter=-1, uSize=-1, uRot=-1, uScreen=-1, uTex=-1, uOpacity=-1, uUseAlpha=-1, uShape=-1, uTint=-1;
    GLint uCorners[3]={-1,-1,-1};
    GLint uMask=-1,uMaskRect=-1,uMaskMode=-1,uHudParams=-1;

    void build(bool batch=false,bool masked=false,const std::string& custom={}){
        std::string vs=HUD_VERTEX_SHADER_SRC,fs=HUD_FRAGMENT_SHADER_SRC;
        if (batch) {
            vs.insert(vs.find('\n')+1,"#define BATCHED\n");
            fs.insert(fs.find('\n')+1,"#define BATCHED\n");
        }
        if(masked){
            vs.insert(vs.find('\n')+1,"#define MASKED\n");
            fs.insert(fs.find('\n')+1,"#define MASKED\n");
        }
        if(!custom.empty()){
            fs.insert(fs.find('\n')+1,"#define CUSTOM_HUD\n");
            fs+="\n#line 1\n"+custom+"\n";
        }
        program=Pipeline::makeProgram(vs.c_str(),fs.c_str());
        uHudParams=gl.GetUniformLocation(program,"uHudParams");
        uMask=gl.GetUniformLocation(program,"uMask");
        uMaskRect=gl.GetUniformLocation(program,"uMaskRect");
        uMaskMode=gl.GetUniformLocation(program,"uMaskMode");
        uCenter=gl.GetUniformLocation(program,"uCenter");
        uSize=gl.GetUniformLocation(program,"uSize");
        uRot=gl.GetUniformLocation(program,"uRot");
        uScreen=gl.GetUniformLocation(program,"uScreen");
        uTex=gl.GetUniformLocation(program,"uTex");
        uOpacity=gl.GetUniformLocation(program,"uOpacity");
        uUseAlpha=gl.GetUniformLocation(program,"uUseAlpha");
        uShape=gl.GetUniformLocation(program,"uShape");
        uTint=gl.GetUniformLocation(program,"uTint");
        for (int i=0; i<3; ++i) {
            const std::string name = "uCorners[" + std::to_string(i) + "]";
            uCorners[i] = gl.GetUniformLocation(program, name.c_str());
        }
        gl.UseProgram(program);
        gl.Uniform1i(uTex,0); //the image is always on texture unit 0
        if(masked)gl.Uniform1i(uMask,1);
    }
    void use(){ gl.UseProgram(program); }
    void destroy(){ if (program!=0 && g_context) gl.DeleteProgram(program); program=0; }
};
HudPipeline g_hudPipeline,g_hudBatch,g_hudMasked;
struct HudShader {
    HudPipeline pipeline;
    std::string source;
    explicit HudShader(std::string text):source(std::move(text)){
        // All windows share a context; don't change the caller's active program
        // (including a render-target callback).
        GLint previous=0;
        glGetIntegerv(GL_CURRENT_PROGRAM,&previous);
        if(previous){
            GLint deleted=0;
            gl.GetProgramiv(GLuint(previous),GL_DELETE_STATUS,&deleted);
            if(deleted)previous=0;
        }
        try{pipeline.build(true,true,source);}
        catch(const std::exception& e){
            pipeline.destroy();
            gl.UseProgram(GLuint(previous));
            throw std::runtime_error(std::string("TRE HUD shader: ")+e.what());
        }
        gl.UseProgram(GLuint(previous));
    }
    void destroy(){
        if(g_glAlive && pipeline.program){
            GLint current=0;
            glGetIntegerv(GL_CURRENT_PROGRAM,&current);
            if(GLuint(current)==pipeline.program)gl.UseProgram(0);
            pipeline.destroy();
        }
    }
    ~HudShader(){destroy();}
    HudShader(const HudShader&)=delete;
    HudShader& operator=(const HudShader&)=delete;
};
using HudShaderParams=std::array<float,4>;
// Retain one graphics-thread-owned reference; Python may release a HUD on
// another thread. Only the graphics thread prunes or destroys GL programs.
std::vector<std::shared_ptr<HudShader>> hudShaders;
void pruneHudShaders(){
    hudShaders.erase(std::remove_if(hudShaders.begin(),hudShaders.end(),
        [](const auto& p){return p.use_count()==1;}),hudShaders.end());
}
std::shared_ptr<HudShader> acquireHudShader(const std::string& source){
    for(const auto& p:hudShaders)if(p->source==source)return p;
    pruneHudShaders();
    auto p=std::make_shared<HudShader>(source);
    hudShaders.push_back(p);
    return p;
}

Mesh g_hudQuad; //the square that every HUD is drawn with: 4 vertices and 2 triangles, created once in start()

// The default sampler is the texture's original linear filter. Only override
// unit 0 (color), preserving edge clamping on sprites and repeat on tiled UVs.
bool smoothing=true;
struct ImageSamplers {
    GLuint nearest[2]{};
    void create() {
        gl.GenSamplers(2,nearest);
        for (int i=0;i<2;++i) {
            if (!nearest[i]) throw std::runtime_error("Could not create image sampler");
            gl.SamplerParameteri(nearest[i],GL_TEXTURE_MIN_FILTER,GL_NEAREST);
            gl.SamplerParameteri(nearest[i],GL_TEXTURE_MAG_FILTER,GL_NEAREST);
            gl.SamplerParameteri(nearest[i],GL_TEXTURE_WRAP_S,i?GL_REPEAT:GL_CLAMP_TO_EDGE);
            gl.SamplerParameteri(nearest[i],GL_TEXTURE_WRAP_T,i?GL_REPEAT:GL_CLAMP_TO_EDGE);
        }
    }
    void destroy() {
        if (nearest[0] || nearest[1]) gl.DeleteSamplers(2,nearest);
        nearest[0]=nearest[1]=0;
    }
    GLuint select(std::optional<bool> smooth,bool tiles=false) const {
        return smooth.value_or(smoothing) ? 0 : nearest[tiles];
    }
} imageSamplers;

// External images and embedded textures both arrive in top-down RGBA8.
unsigned textureLimit() {
    GLint limit = 0;
    glGetIntegerv(GL_MAX_TEXTURE_SIZE, &limit);
    if (limit <= 0) throw std::runtime_error("No texture storage available");
    return static_cast<unsigned>(limit);
}

GLuint uploadImage(const blue::Image& image, GLint wrap, const std::string& path) {
    while (glGetError() != GL_NO_ERROR) {}
    GLuint id = 0;
    glGenTextures(1, &id);
    if (!id) throw std::runtime_error("Could not allocate a texture: " + path);
    glBindTexture(GL_TEXTURE_2D, id);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, wrap);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, wrap);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, image.width, image.height, 0, GL_RGBA,
                 GL_UNSIGNED_BYTE, image.rgba.data());
    if (glGetError() != GL_NO_ERROR) {
        releaseTextures(1, &id);
        throw std::runtime_error("Could not upload the texture: " + path);
    }
    metrics::bytes[id]=size_t(image.width)*image.height*4;
    return id;
}

#include "src/Canvas.h"
#include "src/ResourceCache.h"
#include "src/Textures.h"
#include "src/TextureFormats.h"
#include "src/Text.h"
#ifdef TRE_WEB_EXPERIMENT
namespace media {
std::vector<Canvas*> videos;
void bind(py::module_& m){
    m.def("loadVideo",[](py::args,py::kwargs){throw std::runtime_error("TRE WebGL experiment does not support video");});
    m.def("loadAnimation",[](py::args,py::kwargs){throw std::runtime_error("TRE WebGL experiment does not support video");});
}
}
#else
#include "src/Media.h"
#endif

void loadTextureInto(const std::string& path, GLuint& texture, int& width, int& height, GLint wrap,
                     bool* binaryAlpha=nullptr) {
    auto decoded=resources::image(path,textureLimit());
    const auto& image=*decoded;
    if (binaryAlpha) {
        *binaryAlpha=true;
        for (std::size_t i=3;i<image.rgba.size();i+=4) {
            if (image.rgba[i]!=0 && image.rgba[i]!=255) {
                *binaryAlpha=false;
                break;
            }
        }
    }
    texture = uploadImage(image, wrap, path);
    width = image.width;
    height = image.height;
}

// A model owns its textures. Geometry can be shared by many instances.
std::shared_ptr<Mesh> uploadModelMesh(const blue::MeshData& data, const std::string& name,
                                      const std::vector<uint32_t>* elements=nullptr) {
    const auto& indices=elements ? *elements : data.indices;
    std::shared_ptr<Mesh> mesh(new Mesh, [](Mesh* m) {
        if (g_glAlive) destroyMesh(*m);
        delete m;
    });
    if (!uploadMesh(*mesh, data.vertices.data(), data.vertices.size(),
                    indices.data(), indices.size()))
        throw std::runtime_error("Could not upload the model: " + name);
    mesh->revision=++nextRevision;
    mesh->bounds=phys::Bounds::fromVertices(data.vertices.data(),data.vertices.size()/VERTEX_FLOATS,VERTEX_FLOATS);
    if (!data.normals.empty()) {
        if (data.normals.size()!=data.vertices.size()/VERTEX_FLOATS)
            throw std::runtime_error("Inconsistent vertex normals");
        gl.BindVertexArray(mesh->vao);
        gl.GenBuffers(1,&mesh->normals);
        gl.BindBuffer(GL_ARRAY_BUFFER,mesh->normals);
        gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(data.normals.size()*sizeof(data.normals[0])),
                      data.normals.data(),GL_STATIC_DRAW);
        gl.EnableVertexAttribArray(2);
        gl.VertexAttribPointer(2,3,GL_FLOAT,GL_FALSE,sizeof(data.normals[0]),nullptr);
        gl.BindVertexArray(0);
        gl.BindBuffer(GL_ARRAY_BUFFER,0);
        if (glGetError()!=GL_NO_ERROR) throw std::runtime_error("Could not upload vertex normals");
    }
    return mesh;
}

void loadModel(const std::string& path, Model_set& model, const std::string& overridePath,
               std::shared_ptr<anim::Rig>& rig,std::unique_ptr<anim::Player>& player) {
    auto cached=resources::mesh(path,overridePath.empty());
    const auto& mesh=*cached;
    model.mesh = uploadModelMesh(mesh, path);
    rig=mesh.rig;
    if (rig && (!rig->clips.empty() || !rig->joints.empty())) {
        blue::MeshData geometry;
        geometry.vertices=mesh.vertices;
        geometry.normals=mesh.normals;
        geometry.indices=mesh.indices;
        player=std::make_unique<anim::Player>(std::move(geometry),anim::Rig(*rig));
        rig.reset();
    }
    const auto limit = textureLimit();
    model.material->tiles=mesh.tiles;
    const GLint wrap = mesh.tiles ? GL_REPEAT : GL_CLAMP_TO_EDGE;
    std::unordered_map<std::string, GLuint> cache;
    model.material->textures.reserve(2*mesh.surfaces.size()+2);
    auto resolve = [&](const blue::TextureRef& source) -> GLuint {
        auto [it, fresh] = cache.try_emplace(source.key, 0);
        if (!fresh) return it->second;
        try {
            if (source.raw.width) {
                if (unsigned(source.raw.width)>limit || unsigned(source.raw.height)>limit)
                    throw std::runtime_error("Embedded texture exceeds the GPU size limit");
                it->second = uploadImage(source.raw, wrap, source.key);
            } else {
                auto img = source.encoded.empty() ? *resources::image(source.key, limit)
                                                  : blue::decodeImage(source.encoded, limit);
                it->second = uploadImage(img, wrap, source.key);
            }
            model.material->textures.push_back(it->second);
        } catch (const std::runtime_error& e) {
            // A missing optional texture should not discard valid geometry.
            std::cerr << "Drawing without a texture (" << source.key << "): " << e.what() << '\n';
        }
        return it->second;
    };
    blue::TextureRef replacement;
    replacement.key = overridePath;
    for (auto& range : mesh.ranges) {
        const auto& surface = mesh.surfaces.at(range.surface);
        const auto* ref = overridePath.empty() ? surface.texture.get() : &replacement;
        GLuint id = ref && range.hasUV ? resolve(*ref) : 0;
        GLuint normal=range.hasUV && surface.normalMap ? resolve(*surface.normalMap) : 0;
        if (!model.material->batches.empty()) {
            auto& last = model.material->batches.back();
            if (last.texture == id && last.normalMap == normal && last.color == surface.color && last.first+last.count == range.first) {
                last.count += range.count;
                continue;
            }
        }
        model.material->batches.push_back({range.first, range.count, id, surface.color, normal});
    }
}

// Reuse the immutable VAO and buffers until the last instance is unloaded.
// A weak cache cannot keep geometry alive across quit() and a new GL context.
std::shared_ptr<Mesh> primitiveMesh(blue::Primitive kind, float aspect) {
    static std::unordered_map<blue::Primitive, std::weak_ptr<Mesh>> cache;
    if (aspect != 1) {
        // Only the original loadModel(texture=...) plane follows the image aspect.
        auto plane = blue::makePrimitive(blue::Primitive::Plane);
        for (size_t i=0; i<plane.vertices.size(); i+=VERTEX_FLOATS) plane.vertices[i] *= aspect;
        return uploadModelMesh(plane, "image plane");
    }
    auto& entry = cache[kind];
    if (auto mesh = entry.lock()) return mesh;
    auto mesh = uploadModelMesh(blue::makePrimitive(kind), "primitive");
    entry = mesh;
    return mesh;
}

std::shared_ptr<Mesh> modularMesh(const blue::SphereOptions& o){
    std::string key;
    auto part=[&](const auto& value){key.append(reinterpret_cast<const char*>(&value),sizeof(value));};
    part(o.radius);part(o.segments);part(o.rings);part(o.latitude);part(o.longitude);
    part(o.smoothNormals);part(o.inside);
    return resources::spheres.fetch(key,[&]{return uploadModelMesh(blue::makeSphere(o),"sphere");},
        [](const Mesh& m){return size_t(m.vertexCount)*32+size_t(m.indexCount)*4;});
}
void applyProjection();
blue::Lighting lighting;

// State captured at render() time. GPU geometry and materials are shared
// across submissions, including temporary models released before flip().
using ClipMatrix=std::array<float,16>;
struct Submission {
    Model_set model;
    std::array<float,3> shade;
    ClipMatrix transform,normal;
    ClipMatrix cameraClip,lightClip;
    bool visible,caster;
    GLuint sampler;
    blue::ShadowRegion coverage;
    std::shared_ptr<LiveFrame> image;
    std::shared_ptr<metrics::Stream> stream;
    std::shared_ptr<LiveFrame> normalImage,ormImage;
    // Only nearest sampling keeps a binary mask binary. Use the sampler
    // captured on submission, even if the game switches smoothing later.
    bool cutout() const {
        return model.cutoff>=0 || (!model.additive && !model.blend && sampler!=0 && !image && !model.overrideDiffuse && model.material->binaryAlpha);
    }
};
std::vector<Submission> scene;
#include "src/LocalLights.h"
Mat4 viewProjection(const Camera& c,const Mat4& projection) {
    // Roll is applied in eye space. Keep the legacy two-axis path exact.
    return c.roll==0 ? projection*matRotX(c.pitch)*matRotY(c.yaw) :
        projection*matRotZView(c.roll)*matRotX(c.pitch)*matRotY(c.yaw);
}
Camera shakenCamera(){
    auto c=g_camera;
    c.pos[0]+=cameraShake[0];
    c.pos[1]+=cameraShake[1];
    return c;
}
struct View {
    LocalLights lights;
    Camera camera;
    Mat4 projection,vp,light,lightVP;
    blue::ShadowWindow window;
    bool active=false,opaque=true,lit=false;
} view;

// Check equality of the actual inputs in submission order. No pointer or
// hash comparison can accidentally match a released or overwritten buffer.
struct Caster {
    std::uint64_t geometry,material,frameRevision;
    phys::Transform pose;
    Color color;
    std::array<float,3> shade;
    bool transparent;
    GLuint sampler;
    blue::ShadowRegion region;
    float cutoff,opacity;
    std::array<float,4> uv;
    std::uint64_t mapRevision;
    bool operator==(const Caster& b) const {
        return mapRevision==b.mapRevision && uv==b.uv && cutoff==b.cutoff && opacity==b.opacity && geometry==b.geometry && material==b.material && frameRevision==b.frameRevision && transparent==b.transparent && sampler==b.sampler &&
               pose.pos==b.pose.pos && pose.rot==b.pose.rot && pose.scale==b.pose.scale &&
               color==b.color && shade==b.shade;
    }
};
struct ShadowCache {
    std::vector<Caster> last,current;
    blue::ShadowWindow window;
    bool valid=false;
} shadows;

// Separate conservative tests for the camera and the light. Project the
// local bounds in homogeneous coordinates, without dividing by w. This also
// works for rotated, nonuniform and near-plane crossing geometry.
bool inVolume(const ClipMatrix& out,const phys::Bounds& box,
              blue::ShadowRegion* region=nullptr) {
    double center[4],radius[4];
    for (int i=0;i<4;++i) {
        center[i]=out[i+12];
        radius[i]=1e-6*(1+std::abs(out[i+12]));
        for (int j=0;j<3;++j) {
            double a=out[4*j+i];
            center[i]+=a*box.center[j];
            radius[i]+=std::abs(a)*(.500001*box.size[j]+1e-6*std::abs(box.center[j]));
        }
    }
    double w=center[3]+radius[3];
    for (int i=0;i<3;++i) if (std::abs(center[i])>w+radius[i]) return false;
    if (region) *region=blue::ShadowRegion::project(center,radius,lighting.size);
    return true;
}

void sendMatrix(GLint uniform,const Mat4& m) {
    float f[16];
    for (int i=0;i<16;++i) f[i]=float(m.m[i]);
    gl.UniformMatrix4fv(uniform,1,GL_FALSE,f);
}
void bindTexture(int unit,GLuint id) {
    gl.ActiveTexture(GL_TEXTURE0+unit);
    glBindTexture(GL_TEXTURE_2D,id);
}

// World coordinates projected into an orthonormal light basis. Snap the
// lateral translation to shadow texels to keep stationary silhouettes stable.
Mat4 lightBasis(const Camera& camera,blue::ShadowWindow& window) {
    auto d=lighting.direction;
    double norm=std::sqrt(double(d[0])*d[0]+double(d[1])*d[1]+double(d[2])*d[2]);
    double x=d[0]/norm,y=d[1]/norm,z=d[2]/norm;
    double length=std::hypot(x,z);
    double u=length>1e-8 ? z/length : 1, v=length>1e-8 ? -x/length : 0;
    Mat4 r;
    r.m[0]=u; r.m[4]=0; r.m[8]=v;
    r.m[1]=y*v; r.m[5]=z*u-x*v; r.m[9]=-y*u;
    r.m[2]=x; r.m[6]=y; r.m[10]=z;
    double step=2.*lighting.distance/lighting.size;
    auto project=[&](int i) {
        return r.m[i]*camera.pos[0]+r.m[i+4]*camera.pos[1]+r.m[i+8]*camera.pos[2];
    };
    double px=project(0),py=project(1),pz=project(2);
    window.x=std::round(px/step);
    window.y=std::round(py/step);
    // Hold the depth origin across small translations. Recenter around the
    // new position on exit, avoiding repeated resets at a grid boundary.
    window.z=shadows.valid && std::abs(pz-shadows.window.z)<=lighting.distance/8.
           ? shadows.window.z : pz;
    r.m[12]=px-window.x*step;
    r.m[13]=py-window.y*step;
    r.m[14]=pz-window.z;
    return r;
}

void setupLighting(Pipeline& p) {
    auto& s=lighting;
    view.lights.send(p);
    auto rgb=[](GLint location,blue::Lighting::Vector c,float gain) {
        gl.Uniform3f(location,c[0]*gain/255,c[1]*gain/255,c[2]*gain/255);
    };
    rgb(p.uSun,s.sun,s.intensity);
    rgb(p.uSky,s.sky,s.ambient);
    rgb(p.uGround,s.ground,s.ambient);
    gl.Uniform1f(p.uSpecular,s.specular);
    gl.Uniform1f(p.uGloss,s.shininess);
    gl.Uniform1f(p.uNormalStrength,s.normalStrength);
    gl.Uniform1f(p.uExposure,s.exposure);
    gl.Uniform1f(p.uBias,s.bias);
    gl.Uniform1f(p.uRadius,s.distance);
    gl.Uniform1f(p.uIndirect,s.indirect);
    gl.Uniform1f(p.uBounce,s.bounceRadius);
    gl.Uniform1i(p.uFilter,s.filter);
    gl.Uniform1i(p.uSamples,s.samples);
}

#include "src/Instances.h"

// 0 unlit, 1 reflective shadow map, 2 forward lighting, 3 depth only.
void drawSubmission(const Submission& item,int pass,Pipeline& p,GLsizei countInstances) {
    auto& m=item.model;
    bool lightPass=pass==1 || pass==3;
    gl.Uniform1i(p.uPass,pass);
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
    gl.Uniform1i(p.useORM,item.ormImage && !lightPass?1:0);
    if(item.ormImage && !lightPass)bindTexture(6,item.ormImage->id);
    int motion=0;
    auto& temporal=stella::options;
    if(!lightPass && stella::advanced() && sceneTarget.motion && !m.transparent && effects::frame.stage!=effects::Frame::Capturing){
        motion=1;
        if(countInstances && !item.stream && !m.skin && previousInstances.clips.size()==size_t(countInstances)){
            previousInstances.bind();
            motion=3;
        }else if(!countInstances && !m.skin && m.motionId){
            temporal.now[m.motionId]=item.cameraClip;
            const auto found=temporal.before.find(m.motionId);
            if(found!=temporal.before.end()){
                gl.UniformMatrix4fv(p.previous,1,GL_FALSE,found->second.data());
                ++stats.motionObjects;
                motion=2;
            }
        }
    }
    gl.Uniform1i(p.temporal,motion);
    if(motion && temporal.taa){
        const float x[4]={-.125f,.375f,-.375f,.125f},y[4]={-.375f,-.125f,.125f,.375f};
        gl.Uniform2f(p.jitter,2*x[temporal.phase]/w_x,2*y[temporal.phase]/w_y);
    }else gl.Uniform2f(p.jitter,0,0);
    gl.Uniform3f(p.surface,m.surface[0],m.surface[1],m.surface[2]);
    gl.Uniform3f(p.irradiance,m.irradiance[0],m.irradiance[1],m.irradiance[2]);
#endif
    gl.Uniform1i(p.uSkinned,m.skin?1:0);
    if (m.skin) {
        gl.ActiveTexture(GL_TEXTURE5);
        glBindTexture(GL_TEXTURE_BUFFER,m.skin->texture);
    }
    gl.Uniform1i(p.uInstanced,countInstances?1:0);
    bool query=!offscreenCaptureActive && !lightPass && m.occlusion && m.occlusion->begin(item.cameraClip);
    gl.Uniform1i(p.uStatic,item.stream?1:0);
    gl.Uniform2f(p.uUVBase,m.uv[0],m.uv[1]);
    gl.Uniform2f(p.uUVScale,m.uv[2],m.uv[3]);
    gl.Uniform1i(p.uFilter,m.shadowQuality<0?lighting.filter:m.shadowQuality);
    if (!countInstances || item.stream) gl.UniformMatrix4fv(p.uMVP,1,GL_FALSE,(lightPass?item.lightClip:item.cameraClip).data());
    if (pass==1 || pass==2) {
        if (!countInstances || item.stream) {
            gl.UniformMatrix4fv(p.uModel,1,GL_FALSE,item.transform.data());
            gl.UniformMatrix4fv(p.uNormal,1,GL_FALSE,item.normal.data());
        }
        gl.Uniform1f(p.uSpecular,m.specular<0?lighting.specular:m.specular);
        gl.Uniform1f(p.uGloss,m.shininess<0?lighting.shininess:m.shininess);
        gl.Uniform1f(p.uEmission,m.emission);
        gl.Uniform1f(p.uStrength,m.receiveShadow && lighting.shadows ? lighting.strength : 0.f);
    }
    gl.BindVertexArray(m.mesh->vao);
    auto ranges=[&](float low,float high) {
        gl.Uniform2f(p.uAlphaRange,low,high);
        for (auto& b:m.material->batches) {
            float rgb[3];
            for (int i=0;i<3;++i) rgb[i]=float(item.shade[i]*b.color[i]*m.color[i]/255);
            gl.Uniform3f(p.uShade,rgb[0],rgb[1],rgb[2]);
            gl.Uniform1f(p.uSurfaceAlpha,b.color[3]*(countInstances && !item.stream?1.f:m.opacity));
            GLuint texture=item.image?item.image->id:(m.overrideDiffuse?0:b.texture);
            GLuint normalMap=item.normalImage?item.normalImage->id:(m.overrideNormal?0:b.normalMap);
            gl.Uniform1i(p.uUseTex,texture!=0);
            bool mapped=(pass==1 || pass==2) && lighting.normalMaps && normalMap;
            gl.Uniform1i(p.uUseNormal,mapped);
            if (mapped) bindTexture(1,normalMap);
            bindTexture(0,texture);
            // A single material can cover a replacement topology. The mesh is
            // snapshotted with each submission, including its index count.
            GLsizei count=m.material->batches.size()==1 ? m.mesh->indexCount : GLsizei(b.count);
            const auto* start=reinterpret_cast<const void*>(std::uintptr_t(b.first)*sizeof(std::uint32_t));
            ++stats.draws3D;
            stats.triangles+=uint64_t(count/3)*std::max(1,int(countInstances));
            if (countInstances) {
                ++stats.instancedDraws;
                stats.instances+=countInstances;
                gl.DrawElementsInstanced(GL_TRIANGLES,count,GL_UNSIGNED_INT,start,countInstances);
            } else glDrawElements(GL_TRIANGLES,count,GL_UNSIGNED_INT,start);
        }
    };
    if (!m.transparent) ranges(-1.f,2.f);
    else if (m.cutoff>=0) ranges(m.cutoff,2.f);
    else if (lightPass) ranges(0.5f,2.f);
    else if (item.cutout()) ranges(0.99f,2.f);
    else {
        if(!m.additive && !m.blend)ranges(0.99f,2.f);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA,m.additive?GL_ONE:GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);
        ranges(0.0f,m.additive || m.blend?2.f:0.99f);
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
    }
    if(query)gl.EndQuery(GL_ANY_SAMPLES_PASSED);
}

void drawPass(Pipeline& p,int lightPass,const blue::ShadowRegion* region=nullptr) {
    const bool light=lightPass!=0;
    auto selected=[&](const Submission& sub){
        return light ? sub.caster && (!region || region->overlaps(sub.coverage)) : sub.visible;
    };
    GLuint sampler=0;
    for (std::size_t i=0;i<scene.size();) {
        const auto& first=scene[i++];
        if (!selected(first)) continue;
        const auto& m=first.model;
        // The light pass uses a single alpha test. In the camera pass only
        // opaque surfaces and verified cutouts can merge without reordering.
        bool canBatch=instancing && !first.stream && !m.occlusion && m.material->batches.size()==1 &&
                      (light || !m.transparent || m.additive || m.blend || first.cutout());
        instanceData.clear();
        previousInstances.clips.clear();
        if (canBatch) {
            while (i<scene.size() && instanceData.size()<batchLimit) {
                const auto& next=scene[i];
                if (selected(next)) {
                    if (next.stream || next.model.occlusion || next.image!=first.image || next.normalImage!=first.normalImage || next.ormImage!=first.ormImage || next.sampler!=first.sampler || !compatible(m,next.model,light)) break;
                    if (instanceData.empty()) queueInstance(first,light);
                    queueInstance(next,light);
                }
                ++i;
            }
        }
        if (first.stream) uploadInstances(*m.mesh,first.stream->id);
        else if (!instanceData.empty()) uploadInstances(*m.mesh);
        if (sampler!=first.sampler) {
            sampler=first.sampler;
            gl.BindSampler(0,sampler);
        }
        drawSubmission(first,light?lightPass:(lighting.enabled && m.lit?2:0),p,
                       first.stream?first.stream->count:GLsizei(instanceData.size()));
    }
    if (sampler) gl.BindSampler(0,0);
}

namespace rayImage {
    inline bool globalEnabled=false;
    inline bool active(){return globalEnabled && !offscreenCaptureActive;}
    bool drawGlobal();
}
void flushBackground();
void flushScene() {
    flushBackground();
    view.active=false;
    if (scene.empty()) return;
    blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Scene);
    if(rayImage::active()){
        try{
            profileRays=profileActive;
            if(rayImage::drawGlobal()){
                scene.clear();
                shadows.current.clear();
                return;
            }
        }catch(...){
            // An explicit backend error must not poison the next frame.
            scene.clear();
            shadows.current.clear();
            throw;
        }
    }
    auto& standard=view.opaque?g_opaque:g_pipeline;
    const double farPlane=view.camera.renderDepth;
    const bool extended=farPlane>Camera::defaultRenderDepth;
    auto& p=extended ? (view.opaque?g_extendedOpaque:g_extended) : standard;
    // Keep early depth testing on the ordinary camera and both light passes.
    // Only compile a long-range program if a view actually needs one.
    if (!p.program) p.build(view.opaque,extended);
    auto bind=[&](Pipeline& shader) {
        shader.use();
        if (view.lit) {
            setupLighting(shader);
            sendMatrix(shader.uLightView,view.light);
        }
    };
    bind(p);
    if (extended) {
        gl.Uniform3f(p.uDepthRange,float(Camera::nearPlane),float(1./farPlane),
                     float(1./(std::log2(farPlane)-std::log2(Camera::nearPlane))));
    }
    if (view.lit && lighting.needsMap()) {
        const int size=lighting.size;
        const blue::ShadowUpdate update(size,shadows.valid,shadows.window,view.window,
                                        shadows.last,shadows.current);
        if (update.pixels) {
            shadows.valid=false;
            if (extended) bind(standard);
            bool depthOnly=lighting.indirect==0;
            lightTarget.resize(lighting.size,lighting.size,depthOnly?RenderTarget::ShadowDepth:RenderTarget::Shadow);
            for (int unit=2;unit<=4;++unit) bindTexture(unit,0);
            gl.ActiveTexture(GL_TEXTURE0);
            lightTarget.bind();
            glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
            const bool partial=update.pixels<size*size;
            if (partial) glEnable(GL_SCISSOR_TEST);
            stats.shadowPixels+=update.pixels;
            auto before=stats.draws3D;
            update.visit(size,view.window,[&](blue::ShadowRegion region,int x,int y) {
                if (partial) {
                    glViewport(x,y,size,size);
                    glScissor(region.left+x,region.bottom+y,region.width(),region.height());
                }
                glClear(GL_DEPTH_BUFFER_BIT);
                drawPass(standard,depthOnly?3:1,partial?&region:nullptr);
            });
            stats.shadowDraws+=stats.draws3D-before;
            if (partial) glDisable(GL_SCISSOR_TEST);
            bindScene();
            glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
            shadows.last.swap(shadows.current);
            shadows.window=view.window;
            shadows.valid=true;
            if (extended) p.use();
        }
        gl.Uniform2f(p.uShadowOffset,float(shadows.window.offsetX)/size,float(shadows.window.offsetY)/size);
        bindTexture(2,lightTarget.depth);
        bindTexture(3,lightTarget.color);
        bindTexture(4,lightTarget.facing);
    }
    if(sortMaterials){
        // Keep blending barriers and shadow-cache ordering intact.
        auto safe=[](const Submission& q){return !q.model.transparent || q.cutout();};
        auto i=scene.begin();
        while(i!=scene.end()){
            auto end=std::find_if_not(i,scene.end(),safe);
            auto less=[](const Submission& a,const Submission& b){
                return std::tie(a.model.mesh,a.model.material,a.sampler)<std::tie(b.model.mesh,b.model.material,b.sampler);
            };
#if !defined(TRE_WEB_EXPERIMENT) && !defined(__ANDROID__)
            // Concurrent CPU preparation on disjoint opaque ranges only.
            // No GL context, Python call or unordered blending on the worker.
            if(stella::threads==2 && end-i>=2048){
                auto mid=i+(end-i)/2;
                auto worker=std::async(std::launch::async,[i,mid,less]{std::stable_sort(i,mid,less);});
                std::stable_sort(mid,end,less);
                worker.get();
                std::inplace_merge(i,mid,end,less);
                ++stats.parallelSorts;
            }else
#endif
            std::stable_sort(i,end,less);
            if(end==scene.end())break;
            i=end+1;
        }
    }
    bool vectors=stella::advanced() && sceneTarget.motion && effects::frame.stage!=effects::Frame::Capturing;
    const GLenum mrt[]={GL_COLOR_ATTACHMENT0,GL_NONE,GL_COLOR_ATTACHMENT2};
    if(vectors)gl.DrawBuffers(3,mrt);
    drawPass(p,0);
    if(vectors)gl.DrawBuffers(1,mrt);
    gl.BindVertexArray(0);
    gl.ActiveTexture(GL_TEXTURE0);
    scene.clear();
    shadows.current.clear();
}

void flushHud();
bool prepareView(const Model_set& m) {
    if(offscreenAlphaCapture)throw py::value_error("TRE transparent capture supports HUD drawing only.");
    if (!g_glAlive) return false;
    // Keep background readback valid without locking the resolution on an empty draw.
    if (!m.mesh) { clearFrame(); return false; }
    flushHud();
    beginFrame();
    if (m.blank && m.transparent && !m.diffuseOverride) return false;
    // Keep a caster and its receiver in the same light pass, even if game
    // logic edits the camera between their render() calls. renderScene()
    // explicitly starts a new view. An empty (fully culled) batch can change.
    if (view.active && !scene.empty() && (lighting.needsMap() || rayImage::active())) return true;
    g_camera.follow();
    if (g_camera.dirty) applyProjection();
    const auto& c=view.camera;
    if (view.active && (c.pos[0]!=g_camera.pos[0]+cameraShake[0] || c.pos[1]!=g_camera.pos[1]+cameraShake[1] ||
        c.pos[2]!=g_camera.pos[2] || c.yaw!=g_camera.yaw || c.pitch!=g_camera.pitch || c.roll!=g_camera.roll ||
        c.fov!=g_camera.fov || view.projection.m[0]!=g_proj.m[0])) flushScene();
    if (!view.active) {
        view.camera=shakenCamera();
        view.projection=g_proj;
        view.vp=viewProjection(c,g_proj);
        if (lighting.enabled) {
            view.light=lightBasis(c,view.window);
            view.lights.collect(c,view.projection,view.vp);
        }
        if (lighting.needsMap()) {
            double s=1./lighting.distance;
            view.lightVP=matScale(s,s,-0.5*s)*view.light;
        }
        view.active=view.opaque=true;
        view.lit=false;
    }
    return true;
}

// The translation column is the only one that changes in a position-only
// batch. Keep camera-relative projection in double until the final GPU cast.
struct DrawBasis {
    ClipMatrix model{},normal{},camera{},light{};
    bool cast;
    static void projectAxes(ClipMatrix& out,const Mat4& vp,const Mat4& basis) {
        for (int col=0;col<12;col+=4)
            for (int i=0;i<4;++i)
                out[col+i]=float(vp.m[i]*basis.m[col]+vp.m[4+i]*basis.m[col+1]+vp.m[8+i]*basis.m[col+2]);
    }
    static void projectPosition(ClipMatrix& out,const Mat4& vp,const phys::Vec& p) {
        for (int i=0;i<4;++i)
            out[12+i]=float(vp.m[i]*p[0]+vp.m[4+i]*p[1]+vp.m[8+i]*p[2]+vp.m[12+i]);
    }
    explicit DrawBasis(const Model_set& m):cast(lighting.needsMap() && m.castShadow) {
        const auto axes=m.axes();
        Mat4 basis;
        model[15]=normal[15]=1;
        for (int col=0;col<3;++col) {
            const double inv=1./m.scale[col];
            for (int row=0;row<3;++row) {
                const int i=4*col+row;
                basis.m[i]=axes[col][row]*m.scale[col];
                model[i]=float(basis.m[i]);
                normal[i]=float(axes[col][row]*inv);
            }
        }
        projectAxes(camera,view.vp,basis);
        if (cast) projectAxes(light,view.lightVP,basis);
    }
    void submit(Model_set& m,const anim::SkinBinding* layout,const std::shared_ptr<metrics::Stream>& stream={},bool resolved=false) {
        if(!resolved && (m.facingMode || m.lods)){
            Model_set pose=m;
            if(m.lods){
                double d=std::hypot(m.pos[0]-view.camera.pos[0],m.pos[1]-view.camera.pos[1],m.pos[2]-view.camera.pos[2]);
                for(auto& pair:m.lods->levels)if(d>=pair.first){
                    pose.mesh=pair.second.mesh;pose.material=pair.second.material;pose.skin.reset();
                }
            }
            if(m.facingMode){
                auto target=view.camera.pos;
                if(m.facingMode==2)target[1]=pose.pos[1];
                if(m.facingMode==3)pose.rot=Attachment::cameraPose(view.camera).rot;
                else Attachment::face(pose,target);
                pose.rot=Attachment::compose(pose.rot,m.rot);
            }
            DrawBasis(pose).submit(pose,layout,stream,true);
            return;
        }
        phys::Vec pos;
        for (int i=0;i<3;++i) pos[i]=m.pos[i]-view.camera.pos[i];
        const auto& bounds=stream?stream->bounds:(m.skin?m.skin->bounds:m.mesh->bounds);
        const auto n=stream?stream->count:1;
        double d=0;
        if(std::isfinite(m.distanceLimit) || std::isfinite(m.shadowLimit))
            d=std::hypot(pos[0],pos[1],pos[2]);
        projectPosition(camera,view.vp,pos);
        const bool visible=d<=m.distanceLimit && inVolume(camera,bounds) && (offscreenCaptureActive || !m.occlusion || m.occlusion->visible(camera));
        if(visible)stats.visibleModels+=n;
        else stats.culledModels+=n;
        blue::ShadowRegion region;
        if (cast) projectPosition(light,view.lightVP,pos);
        const bool caster=cast && d<=m.shadowLimit && inVolume(light,bounds,&region);
        // An off-camera object can still be reflected or block a ray.
        if (!visible && !caster && !(rayImage::active() && d<=m.distanceLimit)) return;
        if (m.skin && m.skin->pending) m.skin->upload(*layout);
        for (int i=0;i<3;++i) model[12+i]=float(pos[i]);
        const std::array<float,3> shade={g_shade[0],g_shade[1],g_shade[2]};
        const auto& src=m.source();
        if(src)src->check();
        if(m.normalOverride)m.normalOverride->check();
        if(m.orm)m.orm->check();
        auto normalImage=m.normalOverride?m.normalOverride->image:nullptr;
        auto image=src?src->image:nullptr;
        const GLuint sampler=!image && !normalImage && !m.orm && m.material->textures.empty()?0:imageSamplers.select(m.smooth,m.material->tiles);
        scene.push_back({m,shade,model,normal,camera,light,visible,caster,sampler,region,image,stream,normalImage,m.orm?m.orm->image:nullptr});
        auto& snapshot=scene.back().model;
        if(src)snapshot.uv=composeUV(m.uv,src->rect);
        if(rayImage::active()){
            if(d>m.shadowLimit)snapshot.castShadow=false;
            if(d>m.distanceLimit)snapshot.distanceLimit=-1;
        }
        if(m.opacity<1){
            snapshot.transparent=snapshot.blend=true;
            snapshot.cutoff=-1;
        }
        if (caster) shadows.current.push_back({stream?stream->revision:m.skin?m.skin->revision:m.mesh->revision,m.material->revision,image?image->revision:0,m,m.color,shade,snapshot.transparent,sampler,region,snapshot.cutoff,m.opacity,snapshot.uv,m.mapRevision});
        view.lit|=visible && lighting.enabled && m.lit;
        view.opaque&=!snapshot.transparent;
    }
};

void drawModel(Model_set& m,const anim::SkinBinding* layout) {
    if (!prepareView(m)) return;
    DrawBasis(m).submit(m,layout);
    if (!lighting.enabled && !m.ordered && !rayImage::active()) flushScene();
}

//---------------- HUD: 2D images over the screen ----------------
//A HUD is not a 3D model: it has no vertices of its own, ignores the camera and the depth buffer, and goes through its own
//pipeline (g_hudPipeline). Coordinates are window pixels with (0,0) at the top-left and y going down, the same as mousePosXY()
struct Hud_set : blue::HudGeometry {
    Region sourceRect{0,0,1,1};
    std::array<float,4> uv{0,0,1,1};
    blue::Pixel anchor{};
    int layer=0;
    std::shared_ptr<LiveFrame> storage;
    std::weak_ptr<LiveFrame> live;
    std::weak_ptr<LiveFrame> maskLive;
    std::shared_ptr<LiveFrame> maskStorage; // strong only in deferred layer snapshots
    Region maskRect{0,0,1,1};
    int maskMode=0;
    std::shared_ptr<HudShader> shader;
    HudShaderParams shaderParams{};

    std::optional<bool> smooth;
    GLuint texture=0;             // image only, shapes use the shared quad directly
    Color color{255,255,255};
    int imgW=0, imgH=0;           //size of the image in pixels
    float opacity=1.0f;           //0 = invisible, 1 = as the image is
    bool transparent=true;        //the alpha channel of the image counts (false = the image is drawn opaque)
};

//Draws the HUD over what is already on the screen, with one draw call. It is drawn in the order of the render() calls:
//what is rendered later is on top, so render the HUD after the 3D models of the frame
struct HudInstance {
    float rect[4],rotationFlags[4],color[4],corners[6];
    std::array<float,4> uv;
};
std::vector<HudInstance> hudItems;
GLuint hudTexture=0,hudSampler=0;
std::shared_ptr<LiveFrame> hudMaskFrame;
GLuint hudMaskSampler=0;
Region hudMaskRect{0,0,1,1};
int hudMaskMode=0;
std::shared_ptr<HudShader> hudShader;
HudShaderParams hudShaderParams{};
void resetHudMaskBatch(){
    hudShader.reset();
    hudShaderParams={};
    hudMaskFrame.reset();
    hudMaskSampler=0;
    hudMaskMode=0;
    hudMaskRect={0,0,1,1};
}

bool backgroundDraw=false;
void beginHudDraw(GLuint texture,GLuint sampler) {
    if (sampler) gl.BindSampler(0,sampler);
    if(backgroundDraw){
        // Legacy unlit draws can have already written opaque depth.
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LEQUAL);
        glDepthRange(1,1);
        glDepthMask(GL_FALSE);
    }else glDisable(GL_DEPTH_TEST);
    glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
    glEnable(GL_BLEND);
    if(offscreenAlphaCapture || stella::collecting)
        gl.BlendFuncSeparate(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA,GL_ONE,GL_ONE_MINUS_SRC_ALPHA);
    else glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    gl.ActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D,texture);
    gl.BindVertexArray(g_hudQuad.vao);
}
void endHudDraw(GLuint sampler) {
    if (sampler) gl.BindSampler(0,0);
    gl.BindVertexArray(0);
    glDisable(GL_BLEND);
    glPolygonMode(GL_FRONT_AND_BACK,g_wireframe?GL_LINE:GL_FILL);
    glEnable(GL_DEPTH_TEST);
    if(backgroundDraw){
        glDepthRange(0,1);
        glDepthMask(GL_TRUE);
        glDepthFunc(GL_LESS);
    }
    ++stats.hudDraws;
}
void flushHud() {
    if (hudItems.empty()) return;
    blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Hud);
    if(!hudShader && hudMaskFrame && !g_hudMasked.program)g_hudMasked.build(true,true);
    auto& pipeline=hudShader?hudShader->pipeline:(hudMaskFrame?g_hudMasked:g_hudBatch);
    pipeline.use();
    if(hudShader){
        gl.Uniform4fv(pipeline.uHudParams,1,hudShaderParams.data());
        gl.Uniform1i(pipeline.uMaskMode,hudMaskMode);
    }
    gl.Uniform2f(pipeline.uScreen,float(w_x),float(w_y));
    beginHudDraw(hudTexture,hudSampler);
    if(hudMaskFrame){
        gl.ActiveTexture(GL_TEXTURE1);
        glBindTexture(GL_TEXTURE_2D,hudMaskFrame->id);
        gl.BindSampler(1,hudMaskSampler);
        gl.Uniform4fv(pipeline.uMaskRect,1,hudMaskRect.data());
        gl.Uniform1i(pipeline.uMaskMode,hudMaskMode);
        gl.ActiveTexture(GL_TEXTURE0);
    }
    gl.BindBuffer(GL_ARRAY_BUFFER,hudStream);
    gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(hudItems.size()*sizeof(HudInstance)),
                  hudItems.data(),GL_STREAM_DRAW);
    if (!g_hudQuad.instanced) {
        attribute(2,4,sizeof(HudInstance),offsetof(HudInstance,rect));
        attribute(3,4,sizeof(HudInstance),offsetof(HudInstance,rotationFlags));
        attribute(4,4,sizeof(HudInstance),offsetof(HudInstance,color));
        attribute(5,4,sizeof(HudInstance),offsetof(HudInstance,corners));
        attribute(6,2,sizeof(HudInstance),offsetof(HudInstance,corners)+4*sizeof(float));
        attribute(7,4,sizeof(HudInstance),offsetof(HudInstance,uv));
        g_hudQuad.instanced=true;
    }
    gl.BindBuffer(GL_ARRAY_BUFFER,0);
    gl.DrawElementsInstanced(GL_TRIANGLES,g_hudQuad.indexCount,GL_UNSIGNED_INT,nullptr,
                             GLsizei(hudItems.size()));
    stats.hudItems+=hudItems.size();
    hudItems.clear();
    if(hudMaskFrame){
        gl.BindSampler(1,0);
        gl.ActiveTexture(GL_TEXTURE1);
        glBindTexture(GL_TEXTURE_2D,0);
        gl.ActiveTexture(GL_TEXTURE0);
    }
    endHudDraw(hudSampler);
    resetHudMaskBatch();
}
std::array<std::vector<Hud_set>,3> layers;
void drawHud(const Hud_set& h,bool forceBatch=false,bool draining=false){
    if (!g_glAlive) return;
    if ((h.texture==0 && h.shape==blue::HudShape::Image) || g_hudQuad.vao==0) {
        clearFrame();
        return;
    }
    if(!draining && stella::advanced() && h.layer!=1){
        clearFrame();
        auto& copy=layers[h.layer==3?2:1].emplace_back(h);
        if(!copy.storage)copy.storage=h.live.lock();
        if(!copy.maskStorage)copy.maskStorage=h.maskLive.lock();
        return;
    }
    if(h.layer && !draining){
        clearFrame();
        auto& copy=layers[h.layer-1].emplace_back(h);
        if(!copy.storage)copy.storage=h.live.lock();
        if(!copy.maskStorage)copy.maskStorage=h.maskLive.lock();
        return;
    }
    beginFrame(h.layer!=1);
    double w=h.size[0], hgt=h.size[1];
    if (w<=0.0 || hgt<=0.0 || h.opacity<=0.0f) return; //nothing to see

    auto t=h.transform();
    t.center[0]+=w_x*h.anchor[0];
    t.center[1]+=w_y*h.anchor[1];
    // The quad includes a one-pixel antialiasing fringe. Rotate the padded
    // extents around the actual pivot before rejecting an offscreen HUD.
    double dx=std::abs(t.cosine)*(.5*w+1)+std::abs(t.sine)*(.5*hgt+1);
    double dy=std::abs(t.sine)*(.5*w+1)+std::abs(t.cosine)*(.5*hgt+1);
    if (t.center[0]+dx<0 || t.center[0]-dx>w_x ||
        t.center[1]+dy<0 || t.center[1]-dy>w_y) return;
    if (!draining && hudItems.empty()) { flushScene(); effects::finish(true); }
    GLuint sampler=h.texture ? imageSamplers.select(h.smooth) : 0;
    auto mask=h.maskStorage?h.maskStorage:h.maskLive.lock();
    if(h.maskMode&&!mask)throw std::runtime_error("TRE HUD mask texture was unloaded.");
    GLuint maskSampler=mask?imageSamplers.select(h.smooth):0;
    if (h.shader || mask || hudBatching || forceBatch || h.sourceRect!=Region{0,0,1,1} || h.uv!=std::array<float,4>{0,0,1,1}) {
        if (hudTexture!=h.texture || hudSampler!=sampler || hudItems.size()>=batchLimit ||
            hudShader!=h.shader || (h.shader && hudShaderParams!=h.shaderParams) ||
            hudMaskFrame!=mask || hudMaskMode!=h.maskMode || (mask && (hudMaskRect!=h.maskRect || hudMaskSampler!=maskSampler)))
        {
            if(!hudItems.empty()){
                if(hudTexture!=h.texture)++stats.textureBreaks;
                else if(hudItems.size()>=batchLimit)++stats.capacityBreaks;
                else ++stats.stateBreaks;
            }
            flushHud();
        }
        hudShader=h.shader;
        hudShaderParams=h.shaderParams;
        hudMaskFrame=std::move(mask);
        hudMaskMode=h.maskMode;
        hudMaskRect=h.maskRect;
        hudMaskSampler=maskSampler;
        hudSampler=sampler;
        hudTexture=h.texture;
        HudInstance item{{float(t.center[0]),float(t.center[1]),float(w),float(hgt)},
                         {float(t.cosine),float(t.sine),float(static_cast<int>(h.shape)),float(h.transparent)},
                         {float(h.color[0]/255),float(h.color[1]/255),float(h.color[2]/255),h.opacity},{}};
        if (h.shape==blue::HudShape::Polygon) for (int i=0;i<3;++i)
            for (int j=0;j<2;++j) item.corners[2*i+j]=float(h.corners[i][j]);
        item.uv=composeUV(h.uv,h.sourceRect);
        hudItems.push_back(item);
        if((h.maskMode || h.shader) && !hudBatching && !forceBatch)flushHud();
        return;
    }
    flushHud();
    g_hudPipeline.use();
    gl.Uniform2f(g_hudPipeline.uCenter,(float)t.center[0],(float)t.center[1]);
    gl.Uniform2f(g_hudPipeline.uSize,(float)w,(float)hgt);
    gl.Uniform2f(g_hudPipeline.uRot,(float)t.cosine,(float)t.sine);
    gl.Uniform2f(g_hudPipeline.uScreen,(float)w_x,(float)w_y);
    gl.Uniform1f(g_hudPipeline.uOpacity,h.opacity);
    gl.Uniform1i(g_hudPipeline.uUseAlpha,h.transparent?1:0);
    gl.Uniform1i(g_hudPipeline.uShape, static_cast<int>(h.shape));
    if (h.shape == blue::HudShape::Polygon) {
        for (int i=0; i<3; ++i)
            gl.Uniform2f(g_hudPipeline.uCorners[i], float(h.corners[i][0]), float(h.corners[i][1]));
    }
    gl.Uniform3f(g_hudPipeline.uTint, float(h.color[0]/255), float(h.color[1]/255), float(h.color[2]/255));

    beginHudDraw(h.texture,sampler);
    glDrawElements(GL_TRIANGLES,g_hudQuad.indexCount,GL_UNSIGNED_INT,nullptr);
    ++stats.hudItems;
    endHudDraw(sampler);
}

//Positive = multiplies, negative = divides (-2 means half the size), 0 = keeps the original size
bool validScale(float s) {
    return s>0 && std::isfinite(s) && std::isfinite(1.f/s);
}
float scaleFactor(float s){
    if (s==0.0f) return 1.0f;
    const float result=s>0 ? s : 1.f/(-s);
    if (!validScale(result)) throw py::value_error("TRE model.scale() needs finite scale factors with finite reciprocals.");
    return result;
}

//A model that python holds. Its texture is freed when python releases it or when the engine quits
phys::World physicsWorld;
std::uint64_t nextModelQueryOrder=0;
bool physicsAuto=true, physicsStepped=false;

// Only static geometry needs a one-time readback, on its first edit or clip.
// It stays GPU-only when used as before. GL_COPY_READ_BUFFER leaves the VAO intact.
blue::MeshData readGeometry(const Mesh& mesh) {
    while (glGetError()!=GL_NO_ERROR) {}
    blue::MeshData data;
    auto read=[&](GLuint id,auto& target,std::size_t count) {
        target.resize(count);
        gl.BindBuffer(GL_COPY_READ_BUFFER,id);
#ifdef TRE_GLES_BACKEND
        if(count){
            auto* mapping=glMapBufferRange(GL_COPY_READ_BUFFER,0,GLsizeiptr(count*sizeof(target[0])),GL_MAP_READ_BIT);
            if(!mapping){gl.BindBuffer(GL_COPY_READ_BUFFER,0);throw std::runtime_error("Could not map geometry");}
            std::memcpy(target.data(),mapping,count*sizeof(target[0]));
            if(!glUnmapBuffer(GL_COPY_READ_BUFFER)){gl.BindBuffer(GL_COPY_READ_BUFFER,0);throw std::runtime_error("Geometry read map was invalidated");}
        }
#else
        gl.GetBufferSubData(GL_COPY_READ_BUFFER,0,GLsizeiptr(count*sizeof(target[0])),target.data());
#endif
        gl.BindBuffer(GL_COPY_READ_BUFFER,0);
        if (glGetError()!=GL_NO_ERROR) throw std::runtime_error("Could not read geometry");
    };
    read(mesh.vbo,data.vertices,mesh.vertexCount*VERTEX_FLOATS);
    read(mesh.ebo,data.indices,mesh.indexCount);
    if (mesh.normals) read(mesh.normals,data.normals,mesh.vertexCount);
    return data;
}
std::unordered_set<anim::Player*> playingClips;


#include "src/HudPhysics.h"
void drainLayer(int index){
    auto& items=layers[index];
    if(items.empty())return;
    flushHud();
    backgroundDraw=index==0;
    for(auto& h:items)drawHud(h,true,true);
    flushHud();
    backgroundDraw=false;
    items.clear();
}
void flushBackground(){drainLayer(0);}
void profileWindow(){
    if(profileActive && g_frameStage!=FrameStage::Pending && !offscreenCaptureActive){
        py::module_::import_("tre").attr("_profileWindow")(profileRays);
        profileRays=false;
    }
}
void captureStellaUI();
void finishLayers(){
    flushScene();
    flushHud();
    if(stella::advanced() && (!layers[1].empty() || !layers[2].empty())){
        effects::finish();
        captureStellaUI();
        return;
    }
    if(!layers[1].empty()){
        effects::finish(true);
        drainLayer(1);
    }
    if(!layers[2].empty()){
        effects::finish();
        effects::frame.stage=effects::Frame::Direct;
        drainLayer(2);
    }
}
namespace spatial { void release(Model* model); }
std::unordered_set<Model*> linkedBodies;
void verifyCameraLinks();
struct ModelGroup;
void forgetLight(Model&);
void forgetContacts(Model*);
class Model:public std::enable_shared_from_this<Model>{
public:
    std::optional<ObjectLight> lamp;
    bool registered=false;
    std::uint64_t queryOrder=0,bodyGeneration=0;
    std::weak_ptr<ModelGroup> owner;
    Model_set data;
    std::optional<Attachment> link;
    void poseChanged(){if(body)physicsWorld.changed(*body);}
    void follow(unsigned depth=0,const Camera* camera=nullptr,const Attachment::Angles* aim=nullptr) {
        if (!link) return;
        if (depth>=64) throw py::value_error("TRE attachment chain exceeds 64 models.");
        phys::Transform pose;
        if (link->camera) {
            if (!camera) g_camera.follow();
            pose=Attachment::cameraPose(camera?*camera:g_camera);
        }
        else {
            auto parent=link->target.lock();
            if (!parent || !parent->data.mesh) { link.reset(); return; }
            parent->follow(depth+1,camera);
            pose=parent->data;
        }
        poseChanged();
        data.pos=offsetPoint(pose,link->distance,link->yaw,link->pitch);
        if (link->mode==Attachment::Keep) return;
        if (link->mode==Attachment::Face) {
            phys::Transform frame;
            frame.pos=data.pos;
            frame.rot=link->lastFace;
            Attachment::face(frame,pose.pos);
            link->lastFace=frame.rot;
            pose.rot=frame.rot;
        }
        if(aim) link->local=Attachment::compose(pose.rot,*aim,true);
        data.rot=Attachment::compose(pose.rot,link->local);
    }
    void orient(double x,double y,double z,bool relative=false) {
        poseChanged();
        auto apply=relative?addModelRotation:setModelRotation;
        if (!link) { apply(data,x,y,z); return; }
        follow();
        if (!link || link->mode==Attachment::Keep) {
            apply(data,x,y,z);
            if (link) link->local=data.rot;
            return;
        }
        phys::Transform local;
        local.rot=link->local;
        apply(local,x,y,z);
        link->local=local.rot;
        follow();
    }
    void trackLink() {
        linkedBodies.insert(this);
        body->follow=[](void* owner){
            auto& self=*static_cast<Model*>(owner);
            self.follow();
            if(!self.link)self.body->follow=nullptr;
        };
    }
    void attach(py::handle target,double d,double yaw,double pitch,const std::string& mode) {
        if (!data.mesh) throw std::runtime_error("TRE cannot attach an unloaded model.");
        if (body && body->type==phys::Type::Dynamic)
            throw py::value_error("TRE use a kinematic or static body for an attached model.");
        Attachment next;
        next.mode=Attachment::parse(mode);
        next.local=link?link->local:data.rot;
        next.distance=d; next.yaw=yaw; next.pitch=pitch;
        if (py::isinstance<Camera>(target)) next.camera=true;
        else if (py::isinstance<Model>(target)) {
            auto p=py::cast<Model*>(target)->shared_from_this();
            if (!p->data.mesh) throw std::runtime_error("TRE attachment target was unloaded.");
            next.target=p;
            for (unsigned i=0;p;++i) {
                if (p.get()==this || i>=63) throw py::value_error("TRE attachment cycle or chain longer than 64.");
                p=p->link?p->link->target.lock():nullptr;
            }
        } else throw py::type_error("TRE attachTo() needs a model or tre.camera.");
        auto old=link;
        link=next;
        try {
            verifyCameraLinks();
            follow();
            if (next.mode==Attachment::Keep) data.rot=next.local;
        } catch (...) { link=old; throw; }
        if (body) trackLink();
    }
    float autoAspect=0;
    void refresh() {
        follow(0,view.active && !scene.empty() && (lighting.needsMap() || rayImage::active())?&view.camera:nullptr);
        if (data.material && data.source()) {
            auto& src=*data.source();
            src.check();
            float aspect=float(src.width)/src.height;
            if (!data.overrideDiffuse && autoAspect && autoAspect!=aspect && !player) {
                data.mesh=primitiveMesh(blue::Primitive::Plane,aspect);
                autoAspect=aspect;
                meshEdited();
            }
        }
    }
    bool sphereMesh=false;
    std::optional<blue::SphereOptions> sphereOptions;
    std::unique_ptr<phys::Body> body;
    std::shared_ptr<anim::Rig> rig;
    std::unique_ptr<anim::Player> player;
    bool autoSize=true,autoCenter=true,autoCollider=false;
    const anim::Rig& skeleton() const {
        if (!data.mesh) throw std::runtime_error("TRE cannot use an unloaded model. Call tre.loadModel() again after unload() or quit().");
        static const anim::Rig empty;
        return player ? player->skeleton() : (rig ? *rig : empty);
    }
    anim::Player& animation() {
        if (!data.mesh || !g_glAlive) throw std::runtime_error("TRE cannot use an unloaded model. Call tre.loadModel() again after unload() or quit().");
        if (!player) {
            auto source=readGeometry(*data.mesh);
            anim::Rig skeleton;
            if (rig) {
                if (rig.unique()) skeleton=anim::Rig(*rig);
                else skeleton=*rig;
            }
            player=std::make_unique<anim::Player>(std::move(source),std::move(skeleton));
            player->upload=false;
            rig.reset();
        }
        return *player;
    }
    phys::Bounds bounds() const {
        if(sphereOptions && sphereOptions->full() && (!player || !player->meshModified())){
            double d=sphereOptions->radius*2;
            return {{},{d,d,d}};
        }
        if (!player) return data.mesh->bounds;
        const auto& v=player->source().vertices;
        return phys::Bounds::fromVertices(v.data(),v.size()/VERTEX_FLOATS,VERTEX_FLOATS);
    }
    phys::MeshCollider collisionGeometry() const {
        auto build=[](const blue::MeshData& source){
            return phys::buildCollider(source.vertices,VERTEX_FLOATS,source.indices);
        };
        // Include edits that have not been submitted to the GPU yet. A rig
        // uses its base geometry, independent of visibility or skinning mode.
        if(player)return build(player->source());
        auto& gpu=*data.mesh;
        if(gpu.collisionRevision==gpu.revision){
            if(auto cached=gpu.collisionSource.lock())return cached;
        }
        requireGL();
        struct ReadBinding {
            GLint old=0;
            ReadBinding(){glGetIntegerv(GL_COPY_READ_BUFFER_BINDING,&old);}
            ~ReadBinding(){gl.BindBuffer(GL_COPY_READ_BUFFER,GLuint(old));}
        } guard;
        auto geometry=gpu.raySource && gpu.rayRevision==gpu.revision?
            build(*gpu.raySource):build(readGeometry(gpu));
        gpu.collisionSource=geometry;
        gpu.collisionRevision=gpu.revision;
        return geometry;
    }
    void meshEdited() {
        // resetMesh() can also be a no-op while a culled pose is pending.
        if (data.skin && data.skin->pending) player->upload=true;
        binding.reset();
        cpuOnly=false;
        if (!body || body->controller) return;
        poseChanged();
        if(body->mesh){
            // During a sequence of edits all faces may temporarily collapse.
            // An empty surface must stop colliding, not preserve the old mesh.
            body->useMesh(collisionGeometry(),true);
            return;
        }
        if (autoCollider) body->sphere=sphereMesh;
        if (!autoSize && !autoCenter) return;
        auto box=bounds();
        if (autoSize) body->local.size=box.size;
        if (autoCenter) body->local.center=box.center;
    }
    std::unique_ptr<anim::SkinBinding> binding;
    bool cpuOnly=false;

    bool prepareSkin() {
        if (!gpuSkinning || cpuOnly) return false;
        if (!binding) {
            auto layout=std::make_unique<anim::SkinBinding>();
            std::vector<anim::SkinVertex> vertices;
            if (!layout->build(*player,maxSkinSlots,vertices)) {
                cpuOnly=true;
                return false;
            }
            // Never attach per-instance joint weights to a shared primitive.
            auto base=uploadModelMesh(player->source(),"bind mesh");
            gl.BindVertexArray(base->vao);
            gl.GenBuffers(1,&base->skinStream);
            gl.BindBuffer(GL_ARRAY_BUFFER,base->skinStream);
            gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(vertices.size()*sizeof(vertices[0])),
                          vertices.data(),GL_STATIC_DRAW);
            for (GLuint j=0;j<2;++j) {
                gl.EnableVertexAttribArray(3+j);
                gl.VertexAttribPointer(3+j,4,GL_FLOAT,GL_FALSE,sizeof(anim::SkinVertex),
                    reinterpret_cast<const void*>(j*offsetof(anim::SkinVertex,weights)));
            }
            gl.BindVertexArray(0);
            gl.BindBuffer(GL_ARRAY_BUFFER,0);
            if (glGetError()!=GL_NO_ERROR) throw std::runtime_error("Could not bind skin attributes");
            data.mesh=std::move(base);
            binding=std::move(layout);
        }
        bool changed=false;
        const auto bounds=binding->update(*player,&changed);
        if (!changed && data.skin) {
            player->topology=player->upload=false;
            return true;
        }
        // Snapshot a different palette if render() already queued an earlier
        // pose of this model. The immutable bind mesh is shared by both.
        if (!data.skin || !data.skin.unique()) data.skin=std::make_shared<GpuPose>();
        auto& pose=*data.skin;
        pose.bounds=bounds;
        pose.revision=++nextRevision;
        pose.pending=true;
        player->topology=player->upload=false;
        return true;
    }
    void syncPose() {
        if (!player) return;
        // A GPU palette has no deformed vertices in the bind mesh. Materialize
        // the same pose once, even when RT was enabled while animation paused.
        const bool rays=rayImage::active();
        if (!player->upload && !(rays && data.skin)) return;
        if (!rays && prepareSkin()) return;
        if (data.skin) {
            data.skin.reset();
            binding.reset();
            player->topology=true;
        }
        const auto& pose=player->result();
        ++stats.cpuPoses;
        stats.poseBytes+=pose.vertices.size()*sizeof(float)+pose.normals.size()*sizeof(anim::Vec);
        auto& mesh=data.mesh;
        if (player->topology || !mesh.unique()) {
            // Never change the primitive cache or a pose already queued for drawing.
            mesh=uploadModelMesh(pose,"animated mesh",&player->source().indices);
        } else {
            auto stream=[](GLuint id,const auto& buffer) {
                gl.BindBuffer(GL_ARRAY_BUFFER,id);
                gl.BufferData(GL_ARRAY_BUFFER,GLsizeiptr(buffer.size()*sizeof(buffer[0])),
                              buffer.data(),GL_STREAM_DRAW);
            };
            mesh->bounds=phys::Bounds::fromVertices(pose.vertices.data(),mesh->vertexCount,VERTEX_FLOATS);
            mesh->revision=++nextRevision;
            stream(mesh->vbo,pose.vertices);
            stream(mesh->normals,pose.normals);
            gl.BindBuffer(GL_ARRAY_BUFFER,0);
            if (glGetError()!=GL_NO_ERROR) throw std::runtime_error("Could not update pose");
        }
        if(rays){
            auto cache=std::make_shared<blue::MeshData>(pose);
            cache->indices=player->source().indices;
            mesh->raySource=std::move(cache);
            mesh->rayRevision=mesh->revision;
        }
        player->topology=player->upload=false;
    }

    phys::Body& physics() {
        if (!body) throw std::runtime_error("TRE needs a physics body. Call model.addPhysics() on each participating model first.");
        return *body;
    }
    void removePhysics() {
        if (body) {
            forgetContacts(this);
            linkedBodies.erase(this);
            physicsWorld.detach(*body);
        }
        body.reset();
    }
    void addPhysics(const std::string& kind,const std::string& collider,double mass,bool gravity,
                    double friction,double restitution,bool sensor,
                    const std::optional<phys::Vec>& size,const std::optional<phys::Vec>& offset) {
        if (!data.mesh || !g_glAlive) throw std::runtime_error("Cannot attach physics to an unloaded model");
        if (body) throw std::runtime_error("Remove the current physics body before replacing it");
        if (link && kind=="dynamic") throw py::value_error("TRE detach() before adding dynamic physics.");
        phys::Type type;
        if (kind=="dynamic") type=phys::Type::Dynamic;
        else if (kind=="static") type=phys::Type::Static;
        else if (kind=="kinematic") type=phys::Type::Kinematic;
        else throw py::value_error("TRE model.addPhysics() accepts dynamic, static or kinematic for body.");
        if (collider!="auto" && collider!="box" && collider!="sphere" && collider!="capsule" && collider!="mesh")
            throw py::value_error("TRE model.addPhysics() accepts auto, box, capsule, sphere or mesh for collider.");
        if(collider=="mesh" && (size || offset))
            throw py::value_error("TRE collider='mesh' uses model geometry. Transform the model instead of passing size or offset.");
        auto bounds=this->bounds();
        if (size) {
            for (double x:*size) if (!(x>0)) throw py::value_error("Collider dimensions must be positive");
            bounds.size=*size;
        }
        if (offset) bounds.center=*offset;
        bool sphere=collider=="sphere" || (collider=="auto" && sphereMesh);
        auto next=std::make_unique<phys::Body>(data,bounds,type,sphere,mass,gravity,friction,restitution,sensor);
        next->capsule=collider=="capsule";
        if(collider=="mesh")next->useMesh(collisionGeometry());
        next->queryOwner=this;next->queryOrder=queryOrder;
        (void)phys::Shape(*next);
        physicsWorld.manageQueries();
        physicsWorld.attach(*next);
        ++bodyGeneration;
        autoCollider=collider=="auto";
        autoSize=!size;
        autoCenter=!offset;
        body=std::move(next);
        if (link) trackLink();
    }

    Model()=default;
    Model(const Model&)=delete;
    Model& operator=(const Model&)=delete;
    ~Model(){ unload(); }

    void render(){
        refresh(); syncPose();
        data.motionId=stella::advanced()?queryOrder+1:0;
        drawModel(data,binding.get());
        data.motionId=0;
    }

    //Textures belong to the model. The final owner releases the shared buffers.
    //After this the model is not drawn anymore
    void unload(){
        forgetLight(*this);
        spatial::release(this);
        link.reset();
        removePhysics();
        if (player) playingClips.erase(player.get());
        player.reset();
        binding.reset();
        data.lods.reset(); data.occlusion.reset();
        data.skin.reset();
        rig.reset();
        data.material.reset();
        data.diffuseOverride.reset(); data.normalOverride.reset();
        data.mesh.reset();
    }
};
// A camera may follow a model chain, but a chain feeding that camera cannot
// itself depend on a camera. Models can follow the selected view, so validate
// all window links even when the destination view is inactive.
void validateCameraTarget(std::shared_ptr<Model> model) {
    for (unsigned depth=0; model; ++depth) {
        if (depth>=64 || (model->link && model->link->camera))
            throw py::value_error("TRE camera attachment would create a cycle or exceed 64 models.");
        if (!model->link) return;
        model=model->link->target.lock();
    }
}
void Camera::follow() {
    if (!link) return;
    auto parent=link->target.lock();
    if (!parent || !parent->data.mesh) { link.reset(); return; }
    validateCameraTarget(parent);
    parent->follow();
    const auto next=offsetPoint(parent->data,link->distance,link->yaw,link->pitch);
    if (link->mode==CameraLink::Keep) { pos=next; return; }
    phys::Transform base=parent->data;
    if (link->mode==CameraLink::Face) {
        const double dx=base.pos[0]-next[0],dy=base.pos[1]-next[1],dz=base.pos[2]-next[2];
        const double h=std::hypot(dx,dz);
        if (h==0 && dy==0) { pos=next; return; }
        Camera eye;
        eye.yaw=h?float(std::atan2(dx,-dz)*180/pi_val):yaw;
        eye.pitch=float(-std::atan2(dy,h)*180/pi_val);
        base=Attachment::cameraPose(eye);
    }
    Camera correction;
    correction.yaw=link->control[0];
    correction.pitch=link->control[1];
    correction.roll=link->control[2];
    const auto local=Attachment::cameraPose(correction);
    phys::Transform combined;
    combined.rot=Attachment::compose(base.rot,local.rot);
    const auto a=combined.axes(); // columns of world Ry(-yaw) Rx(-pitch) Rz(-roll)
    const double h=std::hypot(a[2][0],a[2][2]);
    const auto deg=[](double y,double x){ return float(-std::atan2(y,x)*180/pi_val); };
    pitch=deg(-a[2][1],h);
    if (h>1e-7) {
        yaw=deg(a[2][0],a[2][2]);
        roll=deg(a[0][1],a[1][1]);
    } else {
        yaw=deg(-a[0][2],a[0][0]);
        roll=0;
    }
    yaw=float(wrapAngle(yaw));
    roll=float(wrapAngle(roll));
    pos=next;
}
void Camera::attach(py::handle target,double distance,double y,double p,const std::string& mode) {
    if (!py::isinstance<Model>(target)) throw py::type_error("TRE camera.attachTo() needs a model.");
    auto parent=py::cast<Model*>(target)->shared_from_this();
    if (!parent->data.mesh) throw std::runtime_error("TRE camera.attachTo() target was unloaded.");
    validateCameraTarget(parent);
    // Validate before changing the link or pose.
    auto nextMode=Attachment::parse(mode);
    (void)offsetPoint(parent->data,distance,y,p);
    Camera saved=*this;
    follow();
    CameraLink next;
    next.mode=nextMode==Attachment::Copy?CameraLink::Copy:
        nextMode==Attachment::Face?CameraLink::Face:CameraLink::Keep;
    next.target=parent;
    next.distance=distance; next.yaw=y; next.pitch=p;
    next.control=controls();
    link=next;
    try { follow(); } catch (...) { *this=saved; throw; }
}
#include "src/SpatialAudio.h"
void syncLinkedBodies() {
    for (auto i=linkedBodies.begin();i!=linkedBodies.end();) {
        (*i)->follow();
        if ((*i)->link) ++i;
        else { (*i)->body->follow=nullptr; i=linkedBodies.erase(i); }
    }
}
void stepModels(double seconds) {
    syncLinkedBodies();
    physicsWorld.step(seconds);
}
std::vector<std::weak_ptr<Model>> g_models; //every model that was loaded, so quit() can free them
size_t g_modelsPruneAt=64;                  //when g_models reaches this size the entries of released models are removed

//A HUD that python holds (a 2D image over the screen). Its texture is freed when python releases it or when the engine quits
class Hud{
public:
    Hud_set data;
    std::shared_ptr<Canvas> source,maskSource;
    bool naturalSize=false;
    void refresh() {
        if(maskSource){
            maskSource->check();
            data.maskLive=maskSource->image;
            data.maskRect=maskSource->rect;
        }else data.maskLive.reset();
        if (!source) return;
        source->check();
        data.imgW=source->width;
        data.imgH=source->height;
        data.texture=source->image->id;
        data.live=source->image;
        data.sourceRect=source->rect;
        if (naturalSize) data.size={double(data.imgW),double(data.imgH)};
    }
    std::unique_ptr<hudPhysics::Sprite> sprite;
    phys::Body& physics() {
        if (!sprite) throw std::runtime_error("TRE call hud.addPhysics() before using 2D physics.");
        return sprite->body;
    }
    void addPhysics(const std::string& kind,const std::string& collider,double mass,bool gravity,
                    double friction,double restitution,bool sensor,
                    std::optional<blue::Pixel> size,std::optional<blue::Pixel> offset) {
        if (!g_glAlive || (!data.texture && data.shape==blue::HudShape::Image))
            throw std::runtime_error("TRE cannot add physics to an unloaded HUD.");
        if (sprite) throw std::runtime_error("TRE remove the existing HUD body first.");
        phys::Type type;
        if (kind=="dynamic") type=phys::Type::Dynamic;
        else if (kind=="static") type=phys::Type::Static;
        else if (kind=="kinematic") type=phys::Type::Kinematic;
        else throw py::value_error("TRE hud.addPhysics() needs dynamic, static or kinematic.");
        if (collider!="auto" && collider!="circle" && collider!="box")
            throw py::value_error("TRE HUD colliders are auto, box or circle.");
        refresh();
        auto dims=hudPixels(size.value_or(data.size),true);
        if (!dims[0] || !dims[1]) throw py::value_error("TRE HUD collider needs a positive size.");
        bool circle=collider=="circle" || (collider=="auto" &&
            (data.shape==blue::HudShape::Circle || data.shape==blue::HudShape::Ring));
        sprite=std::make_unique<hudPhysics::Sprite>(data,source.get(),naturalSize,
            type,circle,mass,gravity,friction,
            restitution,sensor,size,offset.value_or(blue::Pixel{}));
    }

    Hud()=default;
    Hud(const Hud&)=delete;
    Hud& operator=(const Hud&)=delete;
    ~Hud(){ unload(); }

    void renderInstances(const blue::HudPoints& positions,
                         const std::optional<std::vector<double>>& rotations,
                         const std::optional<blue::HudPoints>& sizes,
                         const std::optional<std::vector<Color>>& colors,
                         const std::optional<std::vector<double>>& opacities,
                         const std::optional<blue::HudPoints>& scales,
                         const std::optional<blue::HudPoints>& pivots) {
        requireGL();
        const auto count=positions.size();
        auto validate=[count](const auto& values,const char* name) {
            if (values && values->size()!=count)
                throw py::value_error((std::string("TRE hud.renderInstances() needs one entry in ")+name+" per position.").c_str());
        };
        validate(rotations,"rotations");
        validate(sizes,"sizes");
        validate(colors,"colors");
        validate(opacities,"opacities");
        validate(scales,"scales");
        validate(pivots,"pivots");
        if (sizes && scales) throw py::value_error("TRE hud.renderInstances() accepts either sizes or scales.");
        if (!count) return;
        refresh();
        if (!data.texture && data.shape==blue::HudShape::Image)
            throw std::runtime_error("TRE cannot render instances of an unloaded HUD.");
        Hud_set copy=data;
        // Check the entire call before any instance reaches the GPU.
        for (std::size_t i=0;i<count;++i) {
            hudPixels(positions[i]);
            if (rotations) checkAngle((*rotations)[i],"rotation");
            if (sizes) hudPixels((*sizes)[i],true);
            if (colors) checkColor((*colors)[i]);
            if (opacities) hudOpacity((*opacities)[i]);
            if (pivots) copy.setPivot((*pivots)[i]);
            if (scales) for (int k=0;k<2;++k) {
                double n=(*scales)[i][k];
                if (!(n>0 && std::isfinite(n) && data.size[k]*n<=std::numeric_limits<float>::max()))
                    throw py::value_error("TRE HUD scale factors must be positive and produce finite pixel sizes.");
            }
        }
        for (std::size_t i=0;i<count;++i) {
            copy.pos=positions[i];
            if (rotations) copy.rot=(*rotations)[i]==360?0:(*rotations)[i];
            if (sizes) copy.size=(*sizes)[i];
            if (scales) for (int k=0;k<2;++k) copy.size[k]=data.size[k]*(*scales)[i][k];
            if (pivots) copy.pivot=(*pivots)[i];
            if (colors) copy.color=(*colors)[i];
            if (opacities) copy.opacity=hudOpacity((*opacities)[i]);
            drawHud(copy,true);
        }
        if (!hudBatching) flushHud();
    }
    void render(){ refresh(); drawHud(data); }

    //Frees the image from the GPU (only possible while the OpenGL context exists). After this the HUD is not drawn anymore
    void unload(){
        sprite.reset();
        if (source) source.reset();
        data.storage.reset();
        data.live.reset();
        maskSource.reset();data.maskStorage.reset();data.maskLive.reset();data.maskMode=0;
        data.shader.reset();data.shaderParams={};
        data.texture=0;
        data.shape=blue::HudShape::Image;
    }
};
std::vector<std::weak_ptr<Hud>> g_huds;     //every HUD that was loaded, so quit() can free them
size_t g_hudsPruneAt=64;

//Python frees a model (or a HUD) when nothing refers to it anymore, but its entry in the list stays until it is removed here.
//Without this the list (and the memory of everything that was ever created) would grow forever.
//It only runs when the list doubles, so the cost per loaded object stays tiny
template<class T>
void forgetReleased(std::vector<std::weak_ptr<T>>& list,size_t& pruneAt){
    if (list.size()<pruneAt) return;
    list.erase(std::remove_if(list.begin(),list.end(),[](const std::weak_ptr<T>& w){ return w.expired(); }),list.end());
    pruneAt=std::max<size_t>(64,list.size()*2);
}
void forgetReleasedModels(){ forgetReleased(g_models,g_modelsPruneAt); }
void forgetReleasedHuds(){ forgetReleased(g_huds,g_hudsPruneAt); }

//Scale from python: one number (all directions) or three numbers (x,y,z)
void setScaleFrom(Model_set& d,const py::object& o,const char* source="model.scale()"){
    if (py::isinstance<py::sequence>(o)){
        auto v=argument<std::array<float,3>>(o,source,"one number or three numbers (x, y, z)");
        d.scale={scaleFactor(v[0]),scaleFactor(v[1]),scaleFactor(v[2])};
    }else{
        float s=scaleFactor(argument<float>(o,source,"one number or three numbers (x, y, z)"));
        d.scale[0]=s; d.scale[1]=s; d.scale[2]=s;
    }
}

void requireGL(){
#ifdef __ANDROID__
    if(androidContextLost)throw std::runtime_error("TRE Android lost its GL context; restart the Activity to reload assets.");
#endif
    if (!g_glAlive) throw std::runtime_error("TRE needs an active window. Call tre.start() before loading models, drawing or changing window settings.");
}

#include "src/CameraPass.h"
#include "src/Offscreen.h"
#include "src/OutputPool.h"
#include "src/Upscaling.h"
#include "src/Volume.h"

//Rebuilds the perspective projection matrix (60 degrees fov by default)
Mat4 cameraProjection(const Camera& c,double aspect){
    double nearP=Camera::nearPlane, farP=c.renderDepth;
    double top=nearP*tan(c.fov*pi_val/360.0)/c.zoom;
    double right=top*aspect;
    Mat4 p;
    p.m[0]=nearP/right;
    p.m[5]=nearP/top;
    p.m[10]=-(farP+nearP)/(farP-nearP);
    p.m[14]=-2.0*nearP*(farP/(farP-nearP));
    p.m[11]=-1.0;
    p.m[15]=0.0;
    return p;
}
void applyProjection(){
    g_proj=cameraProjection(g_camera,double(w_x)/w_y);
    g_camera.dirty=false;
}

//Functions exposed to Python

//Frame rate: -1 = the default (vsync: the monitor refresh rate), 0 = no limit, above 0 = limit in frames per second
bool scriptGroupsActive=false,fixedHooks=false,inFixedTick=false;
double fixedRemainder=0;
double g_targetFps=-1.0;
std::chrono::steady_clock::time_point g_nextFrame=std::chrono::steady_clock::now();

//Vsync only in the default mode: with a limit (or no limit) it is off, so the limit can be above the monitor refresh rate
void applyFrameSettings(){
#ifndef TRE_WEB_EXPERIMENT
    if (g_context) SDL_GL_SetSwapInterval(!offscreenOnly && g_targetFps<0?1:0);
#endif
    g_nextFrame=std::chrono::steady_clock::now();
}

//Waits so that frames do not start faster than g_targetFps (called after each flip)
void limitFrameRate(){
#ifdef TRE_WEB_EXPERIMENT
    return;
#endif
    if (g_targetFps<=0) return;
    using clock=std::chrono::steady_clock;
    g_nextFrame+=std::chrono::duration_cast<clock::duration>(std::chrono::duration<double>(1.0/g_targetFps));
    if (g_nextFrame<=clock::now()){ g_nextFrame=clock::now(); return; } //already late: do not try to catch up
    // setFPS can change the next deadline from another Python thread.
    const auto deadline=g_nextFrame;
    py::gil_scoped_release release;
    blue::waitForFrame(deadline);
}

//Closes the OpenGL context and the window
void destroyWindow(){
    glCaps={};
    if (g_context){ SDL_GL_DeleteContext(g_context); g_context=nullptr; }
    if (g_window){ SDL_DestroyWindow(g_window); g_window=nullptr; }
}

//Reads the real size of the window (it changes when the player resizes it or goes fullscreen) and adapts the drawing to it
blue::MouseLock centerLock;
void updateWindowSize(){
    flushHud();
    int w=0,h=0;
    SDL_GL_GetDrawableSize(g_window,&w,&h);
    if (sceneTarget.fbo) { w=sceneTarget.width; h=sceneTarget.height; }
    if (w>0 && h>0){ w_x=w; w_y=h; }   //a minimized window can report 0
    glViewport(0,0,w_x,w_y);
    g_camera.dirty=true;               //the projection depends on the proportion of the window
    centerLock.resize(g_window);
}

void setResolution(int width,int height) {
    requireGL();
    requireWindowView("setResolution()");
    if (g_frameStage==FrameStage::Drawing) throw std::runtime_error("Set resolution before drawing the frame");
    if (!width && !height) {
        if(offscreenOnly)throw py::value_error("TRE startOffscreen() requires a positive offscreen resolution.");
        sceneTarget.destroy();
    }
    else sceneTarget.resize(width,height,RenderTarget::Scene);
    effects::frame.stage=effects::Frame::Direct;
    updateWindowSize();
    bindScene();
    g_frameStage=FrameStage::Pending;
}
// Change the camera's far clip plane, not the shadow radius, HUD or physics.
void setRenderDepth(py::handle value) {
    if (py::isinstance<py::bool_>(value) || !PyNumber_Check(value.ptr()))
        throw py::type_error("TRE setRenderDepth() needs a real number in world units.");
    const double depth=argument<double>(value,"setRenderDepth()","a real number");
    if (!std::isfinite(depth) || depth<=Camera::nearPlane)
        throw py::value_error("TRE setRenderDepth() needs a finite distance greater than 0.1.");
    if (depth==g_camera.renderDepth) return;
    // All draws in a frame must use the same depth mapping for occlusion.
    if (g_glAlive && g_frameStage==FrameStage::Drawing)
        throw std::runtime_error("TRE setRenderDepth() must be called before drawing the frame.");
    g_camera.renderDepth=depth;
    g_camera.dirty=true;
}
void configureLighting(blue::Lighting config) {
    if(compatShadowLimit)config.size=std::min(config.size,compatShadowLimit);
    requireGL();
    flushScene();
    if(config.direction!=lighting.direction || config.size!=lighting.size ||
       config.distance!=lighting.distance || config.needsMap()!=lighting.needsMap() ||
       (config.indirect==0)!=(lighting.indirect==0) || config.sun!=lighting.sun ||
       config.intensity!=lighting.intensity || config.normalMaps!=lighting.normalMaps ||
       config.normalStrength!=lighting.normalStrength)shadows.valid=false;
    if (!config.needsMap() || config.size!=lighting.size ||
        (config.indirect==0)!=(lighting.indirect==0)) lightTarget.destroy();
    lighting=config;
}

//The square that every HUD is drawn with. Its "uv" are the corners (0,0) top-left .. (1,1) bottom-right of the image
void makeHudQuad(){
    const float vertices[4*VERTEX_FLOATS]={
        //x    y    z     u     v
        0.0f, 0.0f, 0.0f, 0.0f, 0.0f,
        1.0f, 0.0f, 0.0f, 1.0f, 0.0f,
        1.0f, 1.0f, 0.0f, 1.0f, 1.0f,
        0.0f, 1.0f, 0.0f, 0.0f, 1.0f
    };
    const uint32_t indices[6]={0,1,2, 0,2,3};
    if (!uploadMesh(g_hudQuad,vertices,4*VERTEX_FLOATS,indices,6)) throw std::runtime_error("The GPU could not store the HUD quad");
}

void setWindowIcon(blue::Image image) {
    auto surface=SDL_CreateRGBSurfaceWithFormatFrom(image.rgba.data(),image.width,image.height,32,
                                                   image.width*4,SDL_PIXELFORMAT_RGBA32);
    if (!surface) throw std::runtime_error(SDL_GetError());
    SDL_SetWindowIcon(g_window,surface);
    SDL_FreeSurface(surface);
}

//Creates the window and the OpenGL context (3.3 core: there is no fixed pipeline, everything goes through the shaders)
struct FrameInput {
    std::string text;
    std::bitset<SDL_NUM_SCANCODES> keys;
    std::bitset<6> buttons;
    std::int64_t x = 0, y = 0, scrollX = 0, scrollY = 0;
};
struct FrameState {
    FrameInput input;
    bool stopped = false;
    double delta = 0;
    Uint64 last = 0;
};
FrameState frame;
bool paused=false;
double timeScale=1.,rawDelta=0,physicsMs=0;


void engineQuit();
void resetGroups();
#include "src/WindowManager.h"
void verifyCameraLinks() {
    verifyOffscreenCameraLinks();
    if (g_camera.link) validateCameraTarget(g_camera.link->target.lock());
    for (auto& entry:windows::all)
        if (entry.first!=windows::current && entry.second.camera.link)
            validateCameraTarget(entry.second.camera.link->target.lock());
}

void initVideo(const std::optional<std::string>& driver){
    if(driver){
#if defined(__linux__)
        if(*driver!="offscreen")
            throw py::value_error("TRE startOffscreen() driver must be None or 'offscreen'.");
#else
        throw py::value_error("TRE explicit offscreen SDL driver is supported on Linux only; use driver=None.");
#endif
        if(SDL_WasInit(SDL_INIT_VIDEO)){
            const char* current=SDL_GetCurrentVideoDriver();
            if(!current || *driver!=current)
                throw std::runtime_error("TRE cannot switch an already initialized SDL video driver.");
        }
    }
    int result=0;
    std::string error;
    if(driver && !SDL_WasInit(SDL_INIT_VIDEO)){
#if SDL_VERSION_ATLEAST(2,24,0)
#if defined(__linux__) && !defined(__ANDROID__)
        if(!SDL_ResetHint)
            throw std::runtime_error("TRE explicit offscreen selection needs SDL 2.24+. Use driver=None for a hidden window.");
#endif
        // An explicit caller choice, scoped to initialization only; never
        // change the process environment or the default visible-start path.
        const char* old=SDL_GetHint("SDL_VIDEODRIVER");
        std::optional<std::string> saved;
        if(old)saved=old;
        if(SDL_SetHintWithPriority("SDL_VIDEODRIVER",driver->c_str(),SDL_HINT_OVERRIDE)!=SDL_TRUE)
            throw std::runtime_error("TRE could not select SDL offscreen video driver.");
        result=SDL_Init(SDL_INIT_VIDEO);
        if(result!=0)error=SDL_GetError();
        SDL_ResetHint("SDL_VIDEODRIVER");
        if(saved && (!SDL_GetHint("SDL_VIDEODRIVER") || *saved!=SDL_GetHint("SDL_VIDEODRIVER")))
            SDL_SetHintWithPriority("SDL_VIDEODRIVER",saved->c_str(),SDL_HINT_OVERRIDE);
#else
        throw std::runtime_error("TRE explicit offscreen selection needs SDL 2.24+ headers. Use driver=None for a hidden window.");
#endif
    }else{
        result=SDL_Init(SDL_INIT_VIDEO);
        if(result!=0)error=SDL_GetError();
    }
    if(result!=0)
        throw std::runtime_error("TRE start() could not initialize video. Check the display driver. SDL reports: "+error);
    if(driver){
        const char* current=SDL_GetCurrentVideoDriver();
        if(!current || *driver!=current){
            SDL_QuitSubSystem(SDL_INIT_VIDEO);
            throw std::runtime_error("TRE requested SDL offscreen driver was not selected.");
        }
    }
}

void openVideo(int width,int height,const std::string& title,bool resizable,
                const std::string& mode="windowed",int monitor=0,bool maximized=false,
                bool bordered=true,int refresh=0,bool hidden=false,
                const std::optional<std::string>& driver={}){
    if (g_glAlive) throw std::runtime_error("TRE start() already has an active window. Use tre.windowSize() to resize it or call tre.quit() before reopening.");
#ifdef TRE_WEB_EXPERIMENT
    if(hidden || driver)throw py::value_error("TRE WebGL experiment requires a browser canvas, not a native offscreen driver.");
#elif defined(__ANDROID__)
    if(hidden || driver || mode!="windowed" || monitor!=0 || maximized)
        throw py::value_error("TRE Android uses the Activity's primary surface; desktop window modes/drivers are unavailable.");
#endif
    lighting=blue::Lighting::read("lighting.txt",true);
    compatShadowLimit=0;
    w_x=width; w_y=height;
    if (mode!="exclusive" || width || height) blue::Window::validate({width,height});
    if (maximized && mode!="windowed") throw py::value_error("Maximize requires windowed mode");
    win={};
    win.resizable=resizable;
    win.bordered=bordered;
    g_frameStage=FrameStage::Pending;

#if defined(SDL_MAIN_HANDLED)
    SDL_SetMainReady();
#endif
#ifdef __ANDROID__
    // SDL backs up the EGL context and pauses its audio devices while the
    // Activity is in the background. Require the blocking pump so a game frame
    // never continues on an unbound surface.
    SDL_SetHintWithPriority(SDL_HINT_ANDROID_BLOCK_ON_PAUSE,"1",SDL_HINT_OVERRIDE);
    SDL_SetHintWithPriority(SDL_HINT_ANDROID_BLOCK_ON_PAUSE_PAUSEAUDIO,"1",SDL_HINT_OVERRIDE);
    androidBackground=androidResumeFrame=androidContextLost=false;
#endif
    initVideo(driver);
    offscreenOnly=hidden;
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION,3);
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_GLES_BACKEND)
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_EXPERIMENTAL_GLES30)
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION,0);
#else
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION,2);
#endif
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,SDL_GL_CONTEXT_PROFILE_ES);
#else
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION,3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK,SDL_GL_CONTEXT_PROFILE_CORE);
#endif
    SDL_GL_SetAttribute(SDL_GL_DEPTH_SIZE,24); //Depth buffer for 3D

    try{
        blue::openGpuLibrary();
        if(!hidden)blue::Window::bounds(monitor);
        if (mode=="exclusive" && !width && !height) {
            auto desktop=blue::Window::select(monitor,{});
            w_x=desktop.w;
            w_y=desktop.h;
        }
        auto center=hidden?SDL_WINDOWPOS_UNDEFINED:SDL_WINDOWPOS_CENTERED_DISPLAY(monitor);
        g_window=SDL_CreateWindow(title.c_str(),center,center,w_x,w_y,SDL_WINDOW_OPENGL|
                                 (hidden?SDL_WINDOW_HIDDEN:SDL_WINDOW_SHOWN)|
                                 (resizable?SDL_WINDOW_RESIZABLE:0)|(bordered?0:SDL_WINDOW_BORDERLESS)|
                                 (maximized?SDL_WINDOW_MAXIMIZED:0));
        if (!g_window) throw std::runtime_error(std::string("TRE start() could not open the requested window. Check the monitor, resolution and OpenGL 3.3 core driver. SDL reports: ")+SDL_GetError());
        win.handle=g_window;
        if(!hidden){
#if !defined(TRE_WEB_EXPERIMENT) && !defined(__ANDROID__)
            setWindowIcon(blue::decodePng(blue::Bytes(treIcon, treIcon+sizeof(treIcon)),64));
#endif
            win.change(mode,{mode=="exclusive"?width:0,mode=="exclusive"?height:0,refresh},monitor);
        }else if(!(SDL_GetWindowFlags(g_window)&SDL_WINDOW_HIDDEN))
            throw std::runtime_error("TRE could not establish a hidden SDL window.");
        g_context=SDL_GL_CreateContext(g_window);
        if (!g_context) throw std::runtime_error(std::string("TRE start() requires OpenGL 3.3 core. Install the graphics driver or select another GPU. SDL reports: ")+SDL_GetError());
        applyFrameSettings(); //Vsync, unless setFPS was used

        loadGLFunctions();
        glCaps.read();
        blue::verifyGpu(reinterpret_cast<const char*>(glGetString(GL_RENDERER)),
                        reinterpret_cast<const char*>(glGetString(GL_VERSION)));
        g_pipeline.build();
        g_opaque.build(true);
        g_hudPipeline.build();
        g_hudBatch.build(true);
        makeHudQuad();
        imageSamplers.create();
#if defined(TRE_WEB_EXPERIMENT) || defined(TRE_EXPERIMENTAL_GLES30)
        gpuSkinning=false;
        maxSkinSlots=0;
#else
        maxSkinSlots=std::size_t(glCaps.textureBufferSize)/6;
#endif
        gl.GenBuffers(1,&modelStream);
        gl.GenBuffers(1,&hudStream);
        if(hidden)sceneTarget.resize(width,height,RenderTarget::Scene);
    }catch(...){
        sceneTarget.destroy();
        if(modelStream)gl.DeleteBuffers(1,&modelStream);
        if(hudStream)gl.DeleteBuffers(1,&hudStream);
        modelStream=hudStream=0;
        imageSamplers.destroy();
        destroyMesh(g_hudQuad);
        g_hudPipeline.destroy(); g_hudBatch.destroy(); g_hudMasked.destroy();
        g_pipeline.destroy(); g_opaque.destroy(); g_extended.destroy(); g_extendedOpaque.destroy();
        destroyWindow();
        blue::closeGpuLibrary();
        SDL_QuitSubSystem(SDL_INIT_VIDEO);
        offscreenOnly=false;
        throw;
    }
    updateWindowSize(); //the real size of the window
    glEnable(GL_DEPTH_TEST);

    g_glAlive=true;
    applyProjection();
    if(hidden)bindScene();
    windows::start();
}

void engineInit(int width,int height,const std::string& title,bool resizable,
                const std::string& mode="windowed",int monitor=0,bool maximized=false,
                bool bordered=true,int refresh=0,bool hidden=false,
                const std::optional<std::string>& driver={}) {
    auto open=[&]{ openVideo(width,height,title,resizable,mode,monitor,maximized,bordered,refresh,hidden,driver); };
    try { open(); }
    catch (const std::runtime_error& error) {
        // Only retry failed video setup. Never mask invalid arguments or an active context.
        if (g_glAlive || !blue::fallbackGpu()) throw;
        std::cerr<<"TRE discrete GPU unavailable, retrying the default adapter. "<<error.what()<<'\n';
        open();
    }
}

//Frees the models and closes the window. Safe to call more than once
void clearRayCache();
void unloadForQuit(Model&);
void engineQuit(){
    requireWindowView("quit()");
    clearResourceCache();
    paused=false; timeScale=1; rawDelta=physicsMs=0;
    if (stallTrace.enabled) stallTrace.report(SDL_GetCurrentVideoDriver());
    centerLock.release();
    blue::inputDevices::shutdown();
    windows::shutdown();
    g_camera.link.reset();
    g_camera.effects={};
    g_camera.zoom=1;
    effects::shutdown();
    releaseAlphaCaptureProgram();
    reconstruction::shutdown();
    clearRayCache();networkMs.store(0);
    outputPool::clear();
    volume::shutdown();
    scene.clear();
    for(auto& layer:layers)layer.clear();
    metrics::clock.shutdown(); ++metrics::epoch;
    hudItems.clear();
    resetHudMaskBatch();
    instanceData.clear();
    stats=lastStats={};
#ifdef TRE_WEB_EXPERIMENT
    gpuSkinning=false;instancing=true;
#else
    gpuSkinning=instancing=true;
#endif
    hudBatching=false;
    hudTexture=hudSampler=0;
    smoothing=true;
    imageSamplers.destroy();
    previousInstances.destroy();
    if (modelStream) gl.DeleteBuffers(1,&modelStream);
    if (hudStream) gl.DeleteBuffers(1,&hudStream);
    modelStream=hudStream=0;
    view={};
    shadows={};
    sceneTarget.destroy();
    lightTarget.destroy();
    for (auto& w: g_models) if (auto m=w.lock()) { m->registered=false; unloadForQuit(*m); }
    resetGroups();
    lightSources.clear();lightLimit=16;lightCulling=true;
    g_models.clear();
    playingClips.clear();
    physicsWorld={};
    physicsAuto=true;
    physicsStepped=false;
    g_modelsPruneAt=64;
    for (auto& w: g_huds) if (auto h=w.lock()) h->unload();
    g_huds.clear();
    for(auto& shader:hudShaders)shader->destroy();
    hudShaders.clear();
    for (auto* item:canvases) item->unload();
    spatial::active.reset();
    blue::audioInput::shutdown();
    blue::audio::shutdown();
    hudPhysics::reset();
    g_hudsPruneAt=64;
    if (g_glAlive) destroyMesh(g_hudQuad); else g_hudQuad=Mesh();
    g_hudPipeline.destroy(); g_hudBatch.destroy(); g_hudMasked.destroy();
    g_pipeline.destroy(); g_opaque.destroy(); g_extended.destroy(); g_extendedOpaque.destroy();
    g_glAlive=false;
    compatShadowLimit=0;
#ifdef __ANDROID__
    androidBackground=androidResumeFrame=androidContextLost=false;
#endif
    offscreenOnly=false;
    g_frameStage=FrameStage::Pending;
    win={};
    if (g_window) {
        destroyWindow();
        blue::closeGpuLibrary();
        SDL_QuitSubSystem(SDL_INIT_VIDEO);
    }
}

void toggleFullscreen(){
    requireWindowView("toggleFullscreen()");
    requirePresentedWindow("toggleFullscreen()");
    win.toggle();
    updateWindowSize();
}

// Only the optional _pollRaw() compatibility call constructs Python event tuples.
// Normal game frames accumulate SDL events directly in fixed-size native storage.
void pollEvents(FrameInput* input, py::list* raw) {
    requireGL();
    auto emit = [raw](const char* kind, std::int64_t a, std::int64_t b) {
        if (raw) raw->append(py::make_tuple(kind, a, b));
    };
    SDL_Event event;
    while (SDL_PollEvent(&event)) {
#ifdef __ANDROID__
        if(event.type==SDL_APP_WILLENTERBACKGROUND || event.type==SDL_APP_DIDENTERBACKGROUND){
            androidBackground=true;
            frame.input={};
            if(input)*input={};
        }
        if(event.type==SDL_APP_WILLENTERFOREGROUND || event.type==SDL_APP_DIDENTERFOREGROUND){
            androidBackground=false;
            androidResumeFrame=true;
            if(input)*input={};
        }
        if(event.type==SDL_APP_TERMINATING)frame.stopped=true;
        if(event.type==SDL_RENDER_DEVICE_RESET){
            // SDL could not restore the original EGL context. Asset IDs now
            // refer to the old generation; fail explicitly rather than draw
            // corrupted resources. The Activity launcher supports fresh restart.
            androidContextLost=true;
            try{androidRequest("restart",py::bytes("",0));}catch(const std::exception& e){SDL_LogError(SDL_LOG_CATEGORY_RENDER,"%s",e.what());}
            frame.stopped=true;
            if(SDL_GL_GetCurrentContext())g_context=SDL_GL_GetCurrentContext();
            SDL_LogError(SDL_LOG_CATEGORY_RENDER,"TRE Android EGL context lost; restart Activity.");
            break;
        }
#endif
        if(offscreenOnly && (event.type==SDL_KEYDOWN || event.type==SDL_KEYUP ||
            event.type==SDL_TEXTINPUT || event.type==SDL_TEXTEDITING ||
            event.type==SDL_MOUSEMOTION || event.type==SDL_MOUSEBUTTONDOWN ||
            event.type==SDL_MOUSEBUTTONUP || event.type==SDL_MOUSEWHEEL ||
            event.type==SDL_FINGERDOWN || event.type==SDL_FINGERUP || event.type==SDL_FINGERMOTION))
            continue;
        if (blue::inputDevices::event(event)) continue;
        Uint32 native=0;
        switch (event.type) {
            case SDL_TEXTINPUT: native=event.text.windowID; break;
            case SDL_WINDOWEVENT: native=event.window.windowID; break;
            case SDL_KEYDOWN: case SDL_KEYUP: native=event.key.windowID; break;
            case SDL_MOUSEMOTION: native=event.motion.windowID; break;
            case SDL_MOUSEBUTTONDOWN: case SDL_MOUSEBUTTONUP: native=event.button.windowID; break;
            case SDL_MOUSEWHEEL: native=event.wheel.windowID; break;
        }
        auto id=windows::bySDL(native);
        if (!id) continue;
        auto& state=windows::get(id);
        bool active=id==windows::current;
        auto* dest=input && !active ? &state.input : input;
        switch (event.type) {
            case SDL_TEXTINPUT:
                if(dest && dest->text.size()<4096)dest->text+=event.text.text;
                break;
            case SDL_QUIT:
                if (input) frame.stopped = true;
                emit("quit", 0, 0);
                break;
            case SDL_KEYDOWN: {
                const auto& key = event.key.keysym;
                bool altEnter = key.scancode == SDL_SCANCODE_RETURN && (key.mod & KMOD_ALT);
                if (!event.key.repeat) {
                    if (g_window && (key.scancode == SDL_SCANCODE_F11 || altEnter)) {
                        if (active) toggleFullscreen();
                        else { state.properties.toggle(); state.resized=true; }
                    }
                    if (dest && unsigned(key.scancode) < SDL_NUM_SCANCODES) dest->keys.set(key.scancode);
                }
                emit("keydown", key.scancode, event.key.repeat);
                break;
            }
            case SDL_KEYUP: emit("keyup", event.key.keysym.scancode, 0); break;
            case SDL_WINDOWEVENT:
                if (g_window && event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED) {
                    if (active) { win.resized(); updateWindowSize(); }
                    else { state.resized=true; centerLock.resize(state.properties.handle); }
                }
                if (event.window.event==SDL_WINDOWEVENT_FOCUS_GAINED ||
                    event.window.event==SDL_WINDOWEVENT_FOCUS_LOST)
                    centerLock.focus(active?g_window:state.properties.handle,event.window.event==SDL_WINDOWEVENT_FOCUS_GAINED);
                if (event.window.event==SDL_WINDOWEVENT_CLOSE) state.closing=true;
                break;
            case SDL_MOUSEMOTION:
                state.mouseX=event.motion.x;
                state.mouseY=event.motion.y;
                // Position changes caused by visible center confinement are
                // not look input. Relative capture still reports raw motion.
                if (centerLock.owns(active?g_window:state.properties.handle) && !SDL_GetRelativeMouseMode()) break;
                if (dest) { dest->x += event.motion.xrel; dest->y += event.motion.yrel; }
                emit("mouse", event.motion.xrel, event.motion.yrel);
                break;
            case SDL_MOUSEBUTTONDOWN:
                if (dest && event.button.button <= 5) dest->buttons.set(event.button.button);
                emit("mousebuttondown", event.button.button, 0);
                break;
            case SDL_MOUSEWHEEL: {
                std::int64_t sign = event.wheel.direction == SDL_MOUSEWHEEL_FLIPPED ? -1 : 1;
                auto x = sign * event.wheel.x, y = sign * event.wheel.y;
                if (dest) { dest->scrollX += x; dest->scrollY += y; }
                emit("wheel", x, y);
                break;
            }
            case SDL_DROPFILE: case SDL_DROPTEXT: SDL_free(event.drop.file); break;
        }
    }
}

py::list engineRawEvents() {
    py::list raw;
    pollEvents(nullptr, &raw);
    return raw;
}

void updateFrame(bool first) {
    blue::inputDevices::beginFrame();
    frame.input = {};
    if (windows::all.size()>1) for (auto& item:windows::all) item.second.input={};
    pollEvents(&frame.input, nullptr);
#ifdef __ANDROID__
    if(androidContextLost)
        throw std::runtime_error("TRE Android lost its GL context; restart the Activity to reload assets.");
#endif
    windows::handleCloses();
    auto now = SDL_GetPerformanceCounter();
    frame.delta = first ? 1.0/60.0 :
        std::min(0.1, double(now - frame.last) / double(SDL_GetPerformanceFrequency()));
#ifdef __ANDROID__
    // Time spent in Android's blocking event pump is not gameplay time.
    if(androidResumeFrame || androidBackground)frame.delta=0.;
    androidResumeFrame=false;
#endif
    rawDelta=frame.delta;
    frame.delta=paused?0.:rawDelta*timeScale;
    frame.last = now;
}

int mouseButton(const py::object& button) {
    if (py::isinstance<py::str>(button)) {
        auto name = py::cast<std::string>(button);
        auto whitespace = " \t\n\r\v\f";
        name.erase(0, name.find_first_not_of(whitespace));
        name.erase(name.find_last_not_of(whitespace) + 1);
        for (char& c : name) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
        if (name.size() >= 7 && name.compare(name.size()-7, 7, " button") == 0)
            name.resize(name.size()-7);
        static const char* names[] = {"left", "middle", "right", "x1", "x2"};
        for (int i=0; i<5; ++i) if (name == names[i]) return i+1;
        throw py::value_error(("Unknown mouse button: " + name).c_str());
    }
    if (py::isinstance<py::bool_>(button) || !PyIndex_Check(button.ptr()))
        throw py::type_error("Mouse button must be a name or an integer from 1 to 5");
    auto n = py::steal<py::object>(PyNumber_Index(button.ptr()));
    if (!n.is_valid()) throw py::python_error();
    int overflow = 0;
    long value = PyLong_AsLongAndOverflow(n.ptr(), &overflow);
    if (overflow || value < 1 || value > 5) throw py::value_error("Mouse button must be from 1 to 5");
    return int(value);
}

//True while the key with this SDL scancode is held down
bool engineKeyHeld(int scancode){
    requireGL();
    if (offscreenOnly || scancode<=0 || scancode>=SDL_NUM_SCANCODES) return false;
    if (windows::all.size()>1 && SDL_GetKeyboardFocus()!=g_window) return false;
    return SDL_GetKeyboardState(NULL)[scancode]!=0;
}

//SDL scancode of a key name ("w", "space", "escape", "left shift"...), 0 if the name is unknown
int engineScancode(const std::string& name){ return (int)SDL_GetScancodeFromName(name.c_str()); }

int keyCode(const std::string& name) {
    static std::unordered_map<std::string,int> keys;
    auto it = keys.find(name);
    if (it != keys.end()) return it->second;
    int code = engineScancode(name);
    if (code <= 0 || code >= SDL_NUM_SCANCODES)
        throw py::value_error(("Unknown key name: " + name).c_str());
    if (keys.size() < SDL_NUM_SCANCODES) keys.emplace(name, code);
    return code;
}

bool engineMouseHeld(int button){
    requireGL();
    if (offscreenOnly || button<1 || button>5) return false;
    if (windows::all.size()>1 && SDL_GetMouseFocus()!=g_window) return false;
    return (SDL_GetMouseState(nullptr,nullptr)&SDL_BUTTON(button))!=0;
}

std::tuple<int,int> engineMousePosXY(){
    requireGL();
    if(offscreenOnly)return std::make_tuple(0,0);
    if (centerLock.owns(g_window)) return std::make_tuple(w_x/2,w_y/2);
    int x=0,y=0;
    if (windows::all.size()>1 && SDL_GetMouseFocus()!=g_window) {
        auto& state=windows::get(windows::current);
        x=state.mouseX; y=state.mouseY;
    } else SDL_GetMouseState(&x,&y);
    int w,h;
    SDL_GetWindowSize(g_window,&w,&h);
    if (w>0 && h>0) {
        auto r=presentation(w,h);
        x=int(std::floor(double(x-r.x)*w_x/r.w));
        y=int(std::floor(double(y-(h-r.h-r.y))*w_y/r.h));
    }
    return std::make_tuple(x,y);
}

bool engineMouseCaptured(){ requireGL(); return !offscreenOnly && SDL_GetRelativeMouseMode()==SDL_TRUE; }
void engineSetMouseCapture(bool on) {
    requireGL();
    if(offscreenOnly){if(on)requirePresentedWindow("setMouseCap()"); return;}
    if (!on || !centerLock.owns(g_window)) centerLock.release();
    if (engineMouseCaptured()!=on)
        blue::Window::check(SDL_SetRelativeMouseMode(on?SDL_TRUE:SDL_FALSE));
    if (on && centerLock.owns(g_window)) { centerLock.keepRelative(g_window); return; }
    // A previous visible grab must not keep the mouse locked after release.
    if (SDL_GetWindowMouseGrab(g_window)) SDL_SetWindowMouseGrab(g_window,SDL_FALSE);
}
void engineSetMouseGrab(bool on) {
    requireGL();
    if(offscreenOnly){if(on)requirePresentedWindow("setMouseGrab()"); return;}
    centerLock.release();
    if (engineMouseCaptured()) blue::Window::check(SDL_SetRelativeMouseMode(SDL_FALSE));
    SDL_SetWindowMouseGrab(g_window,on?SDL_TRUE:SDL_FALSE);
}
void engineSetMouseLock(bool on,std::optional<bool> restore) {
    requireGL();
    if(offscreenOnly){if(on)requirePresentedWindow("setMouseLock()"); return;}
    if (on) centerLock.enable(g_window);
    else centerLock.release(restore);
}

//Sets the color of the window background (0-255 each). The screen is cleared automatically with it at the start of every frame.
//It can be called before start(); inside a frame it is used from the next frame
void engineWindowColor(std::array<double,3> color){
    g_windowColor=finiteValues(color);
}

//Shows what was drawn
void engineFlip(){
    requireWindowView("flip()");
    g_camera.follow();
    {
        blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Audio);
        blue::audio::collectFinished();
        spatial::update();
        for (auto* source:media::videos) source->advance();
    }
    requireGL();
    clearFrame(); //a frame where nothing was drawn still shows the window color
    finishLayers();
    effects::finish();
    profileWindow();
    if(!offscreenOnly)windows::presentOthers();
    {
        blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Present);
        if(!offscreenOnly)windows::displayFrame();
    }
    metrics::clock.finish();
    stats.cpuMs=std::max(0.,stats.cpuMs-stats.framePacingMs);
    stats.upscaleMs=std::max(0.,stats.upscaleMs-stats.framePacingMs);
    stats.collisionChecks=phys::collisionChecks;
    phys::collisionChecks=0;
    lastStats=stats;
    stats={};
    {
        blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Flush);
        glFlush();
    }
    {
        blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Swap);
        if(!offscreenOnly){
            auto& display=windows::get(windows::current).display;
            // For generated frames the last slot belongs to the real frame.
            // Waiting after its swap instead would bunch the two swaps together.
            if(display.interpolate && g_targetFps>0){
                SwapWait guard;
                MeasureStage wait{lastStats.framePacingMs};
                limitFrameRate();
            }
            SDL_GL_SwapWindow(g_window);
            display.swapped(true);
        }
    }
    g_frameStage=FrameStage::Pending;
    if(!offscreenOnly)windows::adjustDisplay();
    {
        blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Limit);
        if(offscreenOnly || !windows::get(windows::current).display.interpolate)limitFrameRate();
    }
}

#include "src/ImageExport.h"

//Sets the frame rate: a number = limit in frames per second, 0 = no limit, nothing = the default (vsync)
//It can be called before or after start()
void engineSetFPS(const py::object& fps){
    if (fps.is_none()){
        g_targetFps=-1.0;
    }else{
        if (py::isinstance<py::bool_>(fps) || !PyNumber_Check(fps.ptr()))
            throw py::type_error("setFPS needs a number (frames per second), 0 for no limit, or no value for the default (vsync)");
        double value=argument<double>(fps,"setFPS()","a real number or None");
        if (!std::isfinite(value) || value<0.0)
            throw py::value_error("setFPS needs a number >= 0 (0 = no limit)");
        using Clock=std::chrono::steady_clock;
        if (value>0 && 1.0/value>=std::chrono::duration<double>(Clock::duration::max()/2).count())
            throw py::value_error("Frame interval exceeds the clock range");
        g_targetFps=value;
    }
    applyFrameSettings();
}

//Versions used by ver(). The OpenGL ones only exist after start(): None before it
#if defined(__clang__)
#define TRE_COMPILER __VERSION__
#elif defined(_MSC_VER)
#define TRE_COMPILER "MSVC " + std::to_string(_MSC_VER)
#elif defined(__GNUC__)
#define TRE_COMPILER "GCC " __VERSION__
#else
#define TRE_COMPILER "unknown compiler"
#endif
py::dict engineVersions(){
    py::dict d;
    SDL_version linked;   SDL_GetVersion(&linked);   //the SDL that is running
    SDL_version compiled; SDL_VERSION(&compiled);    //the SDL of the headers used to build this file
    d["sdl_linked"]=py::make_tuple((int)linked.major,(int)linked.minor,(int)linked.patch);
    d["sdl_compiled"]=py::make_tuple((int)compiled.major,(int)compiled.minor,(int)compiled.patch);
    d["engine"]="V0.32 (Stella Octangula V2)";
    d["nanobind"]=py::make_tuple(NB_VERSION_MAJOR,NB_VERSION_MINOR,NB_VERSION_PATCH);
    d["compiler"]=std::string(TRE_COMPILER);
    d["cpp"]=(long)__cplusplus;
    auto gl=[](GLenum name)->py::object{
        const GLubyte* s=glGetString(name);
        return s?py::object(py::str(reinterpret_cast<const char*>(s))):py::object(py::none());
    };
    d["opengl"]=g_glAlive?gl(GL_VERSION):py::object(py::none());
    d["glsl"]=g_glAlive?gl(GL_SHADING_LANGUAGE_VERSION):py::object(py::none());
    d["renderer"]=g_glAlive?gl(GL_RENDERER):py::object(py::none());
    d["vendor"]=g_glAlive?gl(GL_VENDOR):py::object(py::none());
    return d;
}

void printVersions() {
    auto info = engineVersions();
    py::object print = py::module_::import_("builtins").attr("print");
    auto dotted = [](py::tuple parts) {
        return std::to_string(py::cast<int>(parts[0])) + "." +
               std::to_string(py::cast<int>(parts[1])) + "." +
               std::to_string(py::cast<int>(parts[2]));
    };
    print("TheRottenEngine (TRE)", info["engine"]);
    std::string version = Py_GetVersion();
    print("  Python    ", version.substr(0, version.find(' ')), "(CPython)");
    print("  nanobind  ", dotted(info["nanobind"]));
    print("  SDL2      ", dotted(info["sdl_linked"]), "(running) |", dotted(info["sdl_compiled"]), "(built with)");
    if (g_glAlive) print("  OpenGL    ", info["opengl"], "| GLSL", info["glsl"], "|", info["renderer"]);
    else print("  OpenGL     available after start()");
    print("  C++       ", int(__cplusplus / 100 % 100), "built with", info["compiler"]);
}

//Name of the GPU that OpenGL is really using, for example "NVIDIA GeForce RTX 3060/PCIe/SSE2".
//Something like "llvmpipe" means that the CPU is drawing instead of a graphics card
std::string engineGpuName(){
    requireGL();
    const GLubyte* name=glGetString(GL_RENDERER);
    return name?std::string(reinterpret_cast<const char*>(name)):std::string("unknown");
}

//Loads a model (and its texture, if any) to memory
//If obj is empty but texture is not, it creates a flat plane (like a sheet of paper) with that texture
//If both are empty, it creates a blank 1x1 plane (shade color). With transparent=true that plane is invisible
//transparent=true makes the alpha channel of the texture count (PNG with transparent areas); false ignores it
std::shared_ptr<Model> engineLoadModel(py::handle object,py::handle texturePath,
                                       py::handle position,const py::object& scale,py::handle angles,std::optional<bool> transparent,py::handle rgb,
                                       const std::string& normalMap,bool lit,std::optional<bool> castShadow,bool receiveShadow,
                                       std::optional<bool> smooth,double radius,int segments,int rings,
                                       blue::Pixel latitude,blue::Pixel longitude,bool smoothNormals,bool inside){
    requireGL();
    const auto obj=argument<std::string>(object,"loadModel().obj","a primitive name or file path as a string");
    auto source=liveSource(texturePath);
    const auto texture=source?std::string{}:argument<std::string>(texturePath,"loadModel().texture","an image path as a string");
    const auto pos=argument<phys::Vec>(position,"loadModel().pos","three numbers (x, y, z)");
    const auto rotation=argument<phys::Vec>(angles,"loadModel().rotation","three angles (x, y, z) in degrees");
    const auto color=argument<Color>(rgb,"loadModel().color","three numbers (red, green, blue)");
    auto md=std::make_shared<Model>();
    if (obj.find('\0')!=std::string::npos || texture.find('\0')!=std::string::npos ||
        normalMap.find('\0')!=std::string::npos)
        throw py::value_error("Model and texture paths cannot contain null characters");
    md->data.pos=finiteValues(pos,"loadModel().pos");
    setModelRotation(md->data,rotation[0],rotation[1],rotation[2]); //0 to 360 each, otherwise ValueError
    setScaleFrom(md->data,scale,"loadModel().scale");
    md->data.transparent=transparent.value_or(defaultAlpha.value_or(bool(source)));

    auto& data = md->data;
    data.material->source=source;
    data.smooth=smooth;
    data.lit=lit;
    data.castShadow=castShadow.value_or(defaultCast);
    data.receiveShadow=receiveShadow;
    data.color = checkColor(color);
    auto kind = obj.empty() ? blue::Primitive::Plane : blue::modelPrimitive(obj);
    blue::SphereOptions options{radius,segments,rings,latitude,longitude,smoothNormals,inside};
    bool modular=radius!=.5 || segments!=48 || rings!=24 || latitude!=blue::Pixel{-90,90} ||
                 longitude!=blue::Pixel{-180,180} || !smoothNormals || inside;
    if(modular && kind!=blue::Primitive::Sphere)
        throw py::value_error("TRE sphere parameters require loadModel('sphere').");
    if(kind==blue::Primitive::Sphere)md->sphereOptions=options;
    md->sphereMesh=kind==blue::Primitive::Sphere && options.full();
    if (kind == blue::Primitive::File) {
        loadModel(obj, data, texture,md->rig,md->player);
    } else {
        data.blank = obj.empty() && texture.empty() && !source;
        float aspect = 1;
        if (source && obj.empty()) aspect=md->autoAspect=float(source->width)/source->height;
        if (!texture.empty()) {
            int w=0, h=0;
            data.material->textures.emplace_back(0);
            loadTextureInto(texture, data.material->textures.back(), w, h, GL_CLAMP_TO_EDGE,
                            &data.material->binaryAlpha);
            if (obj.empty()) aspect = float(w)/h;
        }
        data.mesh = modular ? modularMesh(options) : primitiveMesh(kind, aspect);
        data.material->batches.push_back({0, static_cast<std::uint32_t>(data.mesh->indexCount),
                                data.material->textures.empty() ? 0u : data.material->textures.front(), {1,1,1,1}});
    }

    if (!normalMap.empty()) {
        auto& material=*data.material;
        material.textures.emplace_back(0);
        int w=0,h=0;
        loadTextureInto(normalMap,material.textures.back(),w,h,GL_REPEAT);
        for (auto& batch:material.batches) batch.normalMap=material.textures.back();
    }
    forgetReleasedModels();
    md->queryOrder=nextModelQueryOrder++;
    g_models.push_back(md);
    return md;
}

// Extruded scalable text is a regular model, with a single material and
// independent transform/physics/lighting, just like a built-in primitive.
std::shared_ptr<Model> engineLoadText3D(const std::string& text,std::shared_ptr<Font> font,
    const phys::Vec& pos,const py::object& scale,const phys::Vec& rotation,const Color& color,
    double depth,bool lit,std::optional<bool> castShadow,bool receiveShadow){
    requireGL();
    if(!font)throw py::type_error("TRE loadText3D(): expected a font from loadFont().");
    auto md=std::make_shared<Model>();
    auto& data=md->data;
    data.pos=finiteValues(pos,"loadText3D().pos");
    setScaleFrom(data,scale,"loadText3D().scale");
    setModelRotation(data,rotation[0],rotation[1],rotation[2]);
    data.color=checkColor(color);
    data.lit=lit;
    data.castShadow=castShadow.value_or(defaultCast);
    data.receiveShadow=receiveShadow;
    data.transparent=false;
    data.mesh=uploadModelMesh(font->extrude(text,depth),"3D text");
    data.material->batches.push_back({0,static_cast<std::uint32_t>(data.mesh->indexCount),0,{1,1,1,1}});
    forgetReleasedModels();
    md->queryOrder=nextModelQueryOrder++;
    g_models.push_back(md);
    return md;
}

#include "src/GeometrySwap.h"
#include "src/MeshEditBinding.h"
#include "src/RayImage.h"
void clearRayCache(){rayImage::resetGlobal();rayGpu::cache.reset();rayImage::threadCount=1;}
#include "src/MeshDeformBinding.h"

// Independent transforms and animation clocks. Static geometry and textures
// stay shared. syncPose() already makes vertex buffers private on first edit.
std::shared_ptr<Model> copyModel(const Model& original,const Model_set& state,std::shared_ptr<Model> reuse={}) {
    auto copy=reuse?std::move(reuse):std::make_shared<Model>();
    copy->data=state;
    if(state.occlusion)copy->data.occlusion=std::make_shared<metrics::Occlusion>();
    copy->sphereMesh=original.sphereMesh;
    copy->sphereOptions=original.sphereOptions;
    copy->autoAspect=original.autoAspect;
    copy->rig=original.rig;
    if (original.player) {
        copy->player=std::make_unique<anim::Player>(*original.player);
        auto& clip=*copy->player;
        copy->data.skin.reset();
        clip.upload=clip.topology=true;
        clip.manualStep=false;
        if (clip.isPlaying()) playingClips.insert(&clip);
    }
    if(!copy->registered){
        forgetReleasedModels();
        copy->queryOrder=nextModelQueryOrder++;
        g_models.push_back(copy);
        copy->registered=true;
    }
    return copy;
}

void requireCopySource(Model& model) {
    requireGL();
    if (!model.data.mesh) throw std::runtime_error("TRE cannot copy an unloaded model.");
    model.follow();
    if (model.data.source()) model.data.source()->check();
}

std::shared_ptr<Model> cloneModel(Model& model,std::optional<phys::Vec> pos,
           std::optional<phys::Vec> rotation,py::object scale,std::optional<Color> color) {
    requireCopySource(model);
    auto state=model.data;
    if (pos) state.pos=finiteValues(*pos,"model.clone().pos");
    if (rotation) setModelRotation(state,(*rotation)[0],(*rotation)[1],(*rotation)[2]);
    if (!scale.is_none()) setScaleFrom(state,scale,"model.clone().scale");
    if (color) state.color=checkColor(*color);
    return copyModel(model,state);
}

std::vector<std::shared_ptr<Model>> repeatModel(Model& model,int count,
        std::optional<phys::Vec> step,bool local,std::optional<phys::Vec> start) {
    requireCopySource(model);
    if (count<0) throw py::value_error("TRE model.repeat() needs a non-negative count.");
    auto state=model.data;
    phys::Vec delta{};
    if (step) delta=finiteValues(*step,"model.repeat().step");
    else {
        delta[0]=model.bounds().size[0]*state.scale[0];
        if (!(delta[0]>0)) throw py::value_error("TRE model.repeat() needs an explicit step for a zero-width mesh.");
    }
    if (local) delta=state.toWorld(delta);
    const auto origin=start?finiteValues(*start,"model.repeat().start"):state.pos;
    std::vector<std::shared_ptr<Model>> copies;
    for (int i=0;i<count;++i) {
        const double n=double(i)+(start?0:1);
        for (int j=0;j<3;++j) state.pos[j]=origin[j]+n*delta[j];
        finiteValues(state.pos,"model.repeat().position");
        copies.push_back(copyModel(model,state));
    }
    return copies;
}

#include "src/Gameplay.h"
#include "src/ModelGroup.h"
std::uint64_t simulationFrame=1;
#include "src/Particles.h"
#include "src/StaticInstances.h"
#include "src/RenderControls.h"
#include "src/LightBinding.h"
#include "src/MaterialBinding.h"
#include "src/LiquidSurface.h"
void resetGroups() { clips2D.clear(); rules.clear(); listeners.clear(); staticSets.clear(); emitters.clear(); defaultCast=true; defaultAlpha.reset(); sortMaterials=false; }

// Validate both parameters before committing either one.
void setHudRotation(blue::HudGeometry& h, double degrees, const std::optional<blue::Pixel>& pivot) {
    double value = checkAngle(degrees, "rotation");
    if (pivot) h.setPivot(*pivot);
    h.rot = value;
}

// Update point geometry before explicit transform overrides. All callers work
// on a temporary or a new HUD, so an invalid update leaves the live object intact.
void updateHudBounds(Hud_set& d, const std::optional<blue::Pixel>& pos,
                     const std::optional<blue::Pixel>& size, const std::optional<double>& rotation,
                     const std::optional<blue::HudPoints>& points, const std::optional<double>& thickness,
                     const std::optional<blue::Pixel>& pivot, bool initial = false) {
    if (points) d.setPoints(*points);
    else if (initial && d.shape == blue::HudShape::Polygon)
        throw py::value_error("loadHud('polygon') requires points=[(x1,y1), (x2,y2), (x3,y3)]");
    if (initial && points) {
        d.imgW = static_cast<int>(std::ceil(d.size[0]));
        d.imgH = static_cast<int>(std::ceil(d.size[1]));
    }
    if (size) d.size=hudPixels(*size,true);
    if (thickness) {
        d.setThickness(*thickness);
        if (initial) d.imgH = static_cast<int>(std::ceil(*thickness));
    }
    if (initial && !points) d.pos = {0,0};
    if (pos) d.pos = hudPixels(*pos);
    if (rotation || pivot) setHudRotation(d, rotation.value_or(d.rot), pivot);
}

// A shape uses the same pixel space, transforms and draw order as a HUD image.
std::shared_ptr<Hud> engineLoadHud(py::handle source,py::handle position,
                                   py::handle dimensions,double rotation,
                                   double opacity,bool transparent,py::handle rgb,
                                   py::handle vertices,
                                   const std::optional<double>& thickness,
                                   const std::optional<blue::Pixel>& pivot,
                                   std::optional<bool> smooth) {
    requireGL();
    auto live=liveSource(source);
    const auto image=live?std::string{}:argument<std::string>(source,"loadHud().image","a shape name or image path as a string");
    const auto pos=argument<std::optional<blue::Pixel>>(position,"loadHud().pos","two numbers (x, y) in pixels or None");
    const auto size=argument<std::optional<blue::Pixel>>(dimensions,"loadHud().size","two numbers (width, height) in pixels or None");
    const auto points=argument<std::optional<blue::HudPoints>>(vertices,"loadHud().points","a list of (x, y) pairs or None");
    const auto color=argument<Color>(rgb,"loadHud().color","three numbers (red, green, blue)");
    if (!live && image.empty()) throw std::runtime_error("TRE loadHud() needs an image path or a shape name such as 'square'.");
    auto hud = std::make_shared<Hud>();
    Hud_set& d = hud->data;
    d.smooth=smooth;
    d.color = checkColor(color);
    const auto preset = live ? blue::HudPreset{blue::HudShape::Image} : blue::hudPrimitive(image);
    d.shape = preset.shape;
    if (live) {
        hud->source=live;
        hud->naturalSize=!size;
        hud->refresh();
    } else if (d.shape == blue::HudShape::Image) {
        d.storage=std::make_shared<LiveFrame>();
        loadTextureInto(image, d.storage->id, d.imgW, d.imgH, GL_CLAMP_TO_EDGE);
        d.texture=d.storage->id;
    } else {
        d.imgW = preset.width;
        d.imgH = preset.height;
    }
    d.size = {double(d.imgW), double(d.imgH)};
    updateHudBounds(d, pos, size, rotation, points, thickness, pivot, true);
    d.opacity = hudOpacity(opacity);
    d.transparent = transparent;

    forgetReleasedHuds();
    g_huds.push_back(hud);
    return hud;
}

// The same operations accept one playback or every active copy of a sound.
template<class T>
void bindSoundControls(py::module_& m) {
    namespace audio = blue::audio;
    m.def("pauseSound", [](const T& s) { audio::pauseSound(s); }, py::arg("sound"));
    m.def("resumeSound", [](const T& s) { audio::resumeSound(s); }, py::arg("sound"));
    m.def("stopSound", [](const T& s) { audio::stopSound(s); }, py::arg("sound"));
    m.def("setSoundVolume", [](const T& s, double v) { audio::setSoundVolume(s, v); },
          py::arg("sound"), py::arg("volume"));
    m.def("isSoundPlaying", [](const T& s) { return audio::isSoundPlaying(s); }, py::arg("sound"));
    m.def("isSoundPaused", [](const T& s) { return audio::isSoundPaused(s); }, py::arg("sound"));
}

NB_MODULE(tre,m){
    m.doc()="TheRottenEngine (TRE) for Python. Native 3D graphics, audio, animation and physics.";
    m.attr("__version__")="0.32";
#ifdef __ANDROID__
    m.def("_androidRequest",&androidRequest);
    // Bionic API24 does not export renameat2(), and app-private SELinux can
    // deny hardlinks. RENAME_NOREPLACE is a kernel operation for both files
    // and directories. Never fall back to racy check-then-replace.
    m.def("_androidRenameNoReplace",[](const std::string& source,const std::string& destination){
        if(source.find('\0')!=std::string::npos || destination.find('\0')!=std::string::npos)
            throw py::value_error("TRE invalid Android project path.");
#ifdef SYS_renameat2
        if(syscall(SYS_renameat2,AT_FDCWD,source.c_str(),AT_FDCWD,destination.c_str(),1u)==0)return 0;
        return errno;
#else
        return ENOSYS;
#endif
    });
#endif
    py::module_::import_("atexit").attr("register")(py::cpp_function(&engineQuit));

    m.def("start", [](py::handle width, py::handle height, const std::string& title, bool resizable,
                       const std::string& mode,int monitor,bool maximized,bool bordered,int refresh) {
        const auto w=argument<std::optional<int>>(width,"start().width","an integer pixel count or None");
        const auto h=argument<std::optional<int>>(height,"start().height","an integer pixel count or None");
        bool desktop=mode=="exclusive" && !w && !h;
        if (mode=="exclusive" && w.has_value()!=h.has_value())
            throw py::value_error("Supply both dimensions or neither for exclusive fullscreen");
        if ((w && *w<1) || (h && *h<1)) throw py::value_error("TRE start() needs a positive width and height in pixels, for example tre.start(1280, 720).");
        engineInit(w.value_or(desktop?0:1600),h.value_or(desktop?0:800),title,resizable,
                   mode,monitor,maximized,bordered,refresh);
        resources::graphics=std::this_thread::get_id();
        frame = {};
        updateFrame(true);
        stallTrace.start();
    }, py::arg("width").none()=py::none(), py::arg("height").none()=py::none(), py::arg("title")="TheRottenEngine", py::arg("resizable")=false,
       py::arg("mode")="windowed",py::arg("monitor")=0,py::arg("maximized")=false,
       py::arg("bordered")=true,py::arg("refresh")=0);
    m.def("startOffscreen",[](int width,int height,const std::optional<std::string>& driver){
        blue::Window::validate({width,height});
        engineInit(width,height,"TheRottenEngine (offscreen)",false,"windowed",0,false,true,0,true,driver);
        resources::graphics=std::this_thread::get_id();
        frame={};
        updateFrame(true);
        stallTrace.start();
    },py::arg("width")=1280,py::arg("height")=720,py::kw_only(),py::arg("driver").none()=py::none());
    m.def("isOffscreen",[](){return g_glAlive && offscreenOnly;});
    m.def("windowVisible",[](){
        requireGL();
        auto flags=SDL_GetWindowFlags(g_window);
        return (flags&SDL_WINDOW_SHOWN)!=0 && (flags&SDL_WINDOW_HIDDEN)==0;
    });
    py::class_<Canvas>(m,"TextureSource")
        .def("size",[](Canvas& c){ c.check(); return std::make_tuple(c.width,c.height); })
        .def("textureFormat",[](Canvas& c){
            c.check();
            if(!c.image)throw std::runtime_error("TRE texture has no GPU image.");
            return std::string(c.image->format);
        })
        .def("unload",&Canvas::unload);
    bindTextures(m);
    textureFormats::bind(m);
    bindOffscreen(m);
    reconstruction::bind(m);
    imageExport::bind(m);
    rayImage::bind(m);
    rayImage::bindGlobal(m);
    bindFonts(m);
    m.def("clearCache",[](){
        if(g_glAlive)checkTextureThread();
        clearResourceCache();
        if(g_glAlive)outputPool::clear();
    });
    auto cacheLimits=[](int ram,std::optional<int> gpu,int entries){
        if(g_glAlive)checkTextureThread();
        constexpr int maxMB=sizeof(size_t)>=8?32768:4095;
        if(ram<0 || ram>maxMB || gpu.value_or(0)<0 || gpu.value_or(0)>maxMB || entries<0 || entries>65536)
            throw py::value_error("TRE expected 0..32768 MiB and 0..65536 cache entries.");
    };
    m.def("setTextureCache",[cacheLimits](int ram,std::optional<int> gpu,int count){
        cacheLimits(ram,gpu,count);
        resources::images.configure(ram,count);
        textureCache.configure(gpu.value_or(ram),count);
    },py::arg("ramMB"),py::arg("gpuMB")=py::none(),py::arg("entries")=1024);
    m.def("setMeshCache",[cacheLimits](int ram,std::optional<int> gpu,int count){
        cacheLimits(ram,gpu,count);
        resources::models.configure(ram,count);
        resources::spheres.configure(gpu.value_or(ram),count);
    },py::arg("ramMB"),py::arg("gpuMB")=py::none(),py::arg("entries")=1024);
    m.def("cacheStats",[](){
        py::dict d;
        d["evictions"]=resources::evictions.load();
        d["textureRAM"]=resources::images.usage();
        d["textureVRAM"]=textureCache.usage();
        d["meshRAM"]=resources::models.usage();
        d["sphereVRAM"]=resources::spheres.usage();
        d["hits"]=resources::hits.load();d["misses"]=resources::misses.load();
        return d;
    });
    m.def("_textureLimit",[](){requireGL();return textureLimit();});
    m.def("_graphicsThread",[](){return resources::graphics==std::this_thread::get_id();});
    m.def("_preload",[](std::string kind,std::string path,int variant){
        py::gil_scoped_release release;
        if(kind=="model")resources::mesh(path,variant!=0);
        else if(kind=="image" || kind=="texture")resources::image(path,variant);
        else if(kind=="sound")resources::sound(path);
        else if(kind=="font")cachedFont(path,variant);
        else throw std::invalid_argument("TRE expected image, model, font or sound");
    });
    media::bind(m);
    windows::bind(m);
    m.def("quit", []() {
        requireWindowView("quit()");
        auto module=py::module_::import_("tre");
        auto finish=[](){
            cameraShake={};
            frame.stopped=true;
            fixedHooks=false;fixedRemainder=0;
            engineQuit();
        };
        try { module.attr("_shutdown")(); }
        catch (...) { finish(); throw; }
        finish();
    });
    m.def("stop", []() { requireWindowView("stop()"); frame.stopped = true; });
    m.def("running", []() { return g_glAlive && !frame.stopped; });
    bindParticles(m);
    bindLiquid(m);
    bindQueries(m);
    m.def("pause",[](bool on){paused=on;frame.delta=on?0:rawDelta*timeScale;},py::arg("on")=true);
    m.def("isPaused",[](){return paused;});
    m.def("rawDeltaTime",[](){return rawDelta;});
    m.def("timeScale",[](){return timeScale;});
    m.def("timeScale",[](double factor){
        if(!(factor>=0 && factor<=10))throw py::value_error("Time scale must be in [0,10].");
        timeScale=factor;
        if(!paused)frame.delta=rawDelta*factor;
    },py::arg("factor"));
    m.def("_textInput",[](){return frame.input.text;});
    m.def("_editText",[](bool enable){requireGL();if(enable)SDL_StartTextInput();else SDL_StopTextInput();});
    m.def("_fixedActive",[](bool enable){
        if(!enable)fixedRemainder=0;
        fixedHooks=enable;
    });
    auto continuous=[](phys::Body& b,bool on){
        if(on && (b.type!=phys::Type::Dynamic || b.sensor || b.capsule || b.mesh))
            throw py::value_error("CCD needs a solid dynamic box, circle or sphere");
        b.continuous=on;
    };
    m.def("_clipDepth",[](){return std::array<double,2>{Camera::nearPlane,g_camera.renderDepth};});
    m.def("_pickMesh",rayImage::pickMesh);
    m.def("_surface",[](Model& m,std::array<float,3> values,py::handle orm){
        requireGL();
        windows::checkStella();
        auto source=orm.is_none()?std::shared_ptr<Canvas>{}:textureSource(orm,true);
        if(source && source->rect!=std::array<float,4>{0,0,1,1})
            throw py::value_error("Use a complete ORM texture, not an atlas region");
        m.data.orm=std::move(source);
        m.data.surface=values;
    },py::arg("model"),py::arg("values"),py::arg("orm").none());
    m.def("_irradiance",[](Model& m,std::array<float,3> values){requireGL();windows::checkStella();m.data.irradiance=values;});
    m.def("_renderThreads",[](int n){
        if(n!=1 && n!=2)throw py::value_error("Use 1 or 2 render preparation threads");
#if defined(TRE_WEB_EXPERIMENT) || defined(__ANDROID__)
        if(n!=1)throw py::value_error("Parallel sorting requires a desktop build");
#endif
        stella::threads=n;
        if(n==2)sortMaterials=true;
    });
    m.def("_ccd",[continuous](Model& m,bool on){continuous(m.physics(),on);});
    m.def("_ccd",[continuous](Hud& h,bool on){continuous(h.physics(),on);});
    m.def("_bodyInfo",[](Model& model){
        model.follow();
        auto& b=model.physics();
        phys::Shape shape(b);
        return py::make_tuple(shape.center,shape.axis,shape.half,b.solverMassInv(),b.sphere,shape.extent);
    });
    m.def("_nodeBasis",[](Model& m,const std::string& name){
        auto& player=m.animation();
        auto index=player.skeleton().find(name);
        const auto& mat=player.transforms()[index];
        std::array<anim::Vec,3> axes{};
        for(int i=0;i<3;++i)for(int j=0;j<3;++j)axes[i][j]=mat.m[j][i];
        return axes;
    });
    m.def("_scriptsActive", [](bool active){scriptGroupsActive=active;});
    m.def("flip", []() {
        if(inFixedTick)throw std::runtime_error("Recursive flip during fixed_update");
        if(scriptGroupsActive){
            requireWindowView("flip()");
            requireGL();
            MeasureStage scripts{stats.scriptMs};
            py::module_::import_("tre").attr("_runScripts")();
        }
        if(profileOverlay)py::module_::import_("tre").attr("_profileOverlay")();
        engineFlip();
        ++simulationFrame;
        {
            blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Events);
            updateFrame(false);
        }
        {
            blue::StallTrace::Timer timer(stallTrace,blue::StallTrace::Simulation);
            auto started=std::chrono::steady_clock::now();
            advanceSprites(frame.delta);
            if(frame.delta)tickGroups(frame.delta);
            auto advance=[](double seconds){
                if(physicsAuto && !physicsStepped && !physicsWorld.empty())stepModels(seconds);
                if(seconds && !physicsStepped && !listeners.empty())sampleContacts();
                if(hudPhysics::automatic && !hudPhysics::stepped && !hudPhysics::world.empty())
                    hudPhysics::step(seconds);
            };
            if(fixedHooks && frame.delta>0){
                constexpr double dt=1./120;
                fixedRemainder+=frame.delta;
                auto tick=py::module_::import_("tre").attr("_fixedTick");
                // Same bounded clock as physics. No callbacks on synthetic frames.
                while(fixedRemainder+1.e-12>=dt && !paused){
                    fixedRemainder=std::max(0.,fixedRemainder-dt);
                    struct TickGuard {
                        TickGuard(){inFixedTick=true;}
                        ~TickGuard(){inFixedTick=false;}
                    } guard;
                    tick(dt);
                    if(!g_glAlive || frame.stopped)return;
                    if(!paused)advance(dt);
                }
            }else advance(frame.delta);
            physicsStepped=false;
            hudPhysics::stepped=false;
            physicsMs=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-started).count();
            for (auto i=playingClips.begin();i!=playingClips.end();) {
                auto& a=**i;
                if (a.automatic && !a.manualStep && frame.delta>0) a.step(frame.delta);
                a.manualStep=false;
                if (!a.isPlaying()) i=playingClips.erase(i);
                else ++i;
            }
        }
        stallTrace.finishFrame(lastStats.shadowPixels,frame.delta);
        py::module_::import_("tre").attr("_afterFrame")();
    });
    m.def("setWind2D",[](blue::Pixel v){ hudPhysics::world.setWind(hudPhysics::vec(v)); },py::arg("velocity"));
    m.def("getWind2D",[](){ return hudPhysics::pair(hudPhysics::world.wind()); });
    m.def("setGravity2D",[](blue::Pixel v){ hudPhysics::world.setGravity(hudPhysics::vec(v)); },py::arg("gravity"));
    m.def("getGravity2D",[](){ return hudPhysics::pair(hudPhysics::world.gravity()); });
    m.def("setPhysicsAuto2D",[](bool on){ hudPhysics::automatic=on; },py::arg("on"));
    m.def("stepPhysics2D",[](double dt){ requireGL(); if(!paused)hudPhysics::step(dt); hudPhysics::stepped=true; },py::arg("dt"));
    m.def("setWind",[](phys::Vec v){ physicsWorld.setWind(v); },py::arg("velocity"));
    m.def("getWind",[](){ return vectorTuple(physicsWorld.wind()); });
    m.def("setGravity",[](phys::Vec v){ physicsWorld.setGravity(v); },py::arg("gravity"));
    m.def("getGravity",[](){ return vectorTuple(physicsWorld.gravity()); });
    m.def("setPhysicsAuto",[](bool on){ physicsAuto=on; },py::arg("on"));
    m.def("stepPhysics",[](double seconds){
        requireGL();
        if(!paused){stepModels(seconds); sampleContacts();}
        physicsStepped=true;
    },py::arg("dt"));
    m.def("deltaTime", []() { return frame.delta; });
    m.def("ver", &printVersions);
    m.def("_compatPolicy",[](bool enabled,bool silent,int limit){
        if(limit!=0 && limit!=512 && limit!=1024 && limit!=2048)
            throw py::value_error("Invalid compatibility shadow limit");
        if(limit)requireGL();
        allowCompatibility=enabled;
        blue::audio::permitSilent=silent;
        compatShadowLimit=limit;
        if(limit && lighting.size>limit)configureLighting(lighting);
    });
    m.def("_compatState",[](){
        const auto* driver=SDL_GetCurrentVideoDriver();
        return py::make_tuple(g_glAlive,driver?driver:"",gpuSkinning,lighting.size,blue::audio::silentOutput);
    });
    m.def("gpuCapabilities", []()->py::object {
        return g_glAlive?py::object(glCaps.report()):py::object(py::none());
    }, "Actual OpenGL context capabilities, or None before start() and after quit().");
    blue::bindGpu(m, g_glAlive);

    namespace audio = blue::audio;
    py::class_<audio::Sound>(m, "Sound")
        .def("duration", &audio::Sound::duration, "Duration in seconds.")
        .def("unload", &audio::Sound::unload, "Stop all copies and release the decoded audio.");
    py::class_<audio::Playback>(m, "Playback");
    m.def("loadSound", [](py::handle input){
        auto path=argument<std::string>(input,"loadSound().path","an audio file path as a string");
        py::gil_scoped_release release;
        return resources::sound(path);
    }, py::arg("path").none(),
          "Decode a mono or stereo WAV, AIFF, MP3, FLAC or Ogg Vorbis file.");
    m.def("playSound", [](py::handle sound,py::handle volume,bool loop,py::handle source,
                          double minDistance,double maxDistance) {
        return spatial::play(sound,volume,loop,spatial::source(nullptr,source,minDistance,maxDistance));
    }, py::arg("sound").none(), py::arg("volume").none()=1.0, py::arg("loop")=false,
       py::kw_only(), py::arg("source").none()=py::none(),
       py::arg("minDistance")=1.0, py::arg("maxDistance")=50.0,
       "Play normally, at a world point or on a model. Volume ranges from 0.0 to 1.0.");
    m.def("setSoundSource",&spatial::setSource,py::arg("playback"),
          py::arg("source").none()=py::none(),py::kw_only(),
          py::arg("minDistance")=1.0,py::arg("maxDistance")=50.0,
          "Retarget one playing or paused sound. None restores normal stereo.");
    bindSoundControls<audio::Sound>(m);
    bindSoundControls<audio::Playback>(m);
    m.def("setSoundPitch",&audio::setSoundPitch,py::arg("playback"),py::arg("pitch")=1.0,
          "Change one voice's playback speed/pitch (0.25..4) without restarting.");
    m.def("setSoundDistortion",&audio::setSoundDistortion,py::arg("playback"),py::arg("amount")=0.0,
          "Apply per-voice soft saturation (0..1) before spatial pan and volume.");
    m.def("stopAllSounds", &audio::stopAllSounds);
    m.def("setMasterVolume", &audio::setMasterVolume, py::arg("volume"));
    blue::audioInput::bind(m);
    m.def("getMasterVolume", &audio::getMasterVolume);

    // Low-level entry points kept for existing games.
    m.def("_start",[](int w,int h,const std::string& t,bool r){ engineInit(w,h,t,r); },py::arg("width"),py::arg("height"),py::arg("title"),py::arg("resizable")=false);
    m.def("_quit",&engineQuit);
    using Pair=blue::Window::Pair;
    using Mode=blue::Window::Mode;
    m.def("resolution",[](){ requireGL(); return py::make_tuple(w_x,w_y); });
    m.def("setResolution",[](){ windows::manualResolution(0,0); });
    m.def("setResolution",[](int width,int height){
        blue::Window::validate({width,height});
        windows::manualResolution(width,height);
    },py::arg("width"),py::arg("height"));
    m.def("loadLighting",[](const std::string& file){
        configureLighting(blue::Lighting::read(file));
        shadows.valid=false; // Explicit file reload preserves the legacy full refresh.
    },py::arg("path")="lighting.txt");
    m.def("setLighting",[](bool on){
        auto config=lighting;
        config.enabled=on;
        configureLighting(config);
    },py::arg("on"));
    m.def("setRenderDepth",&setRenderDepth,py::arg("depth").none()=Camera::defaultRenderDepth,
          "Set the current window camera far plane in world units. Call before drawing; default 5000.");
    m.def("renderScene",[](){
        requireGL();
        if (g_camera.effects.enabled() && g_frameStage==FrameStage::Pending) clearFrame();
        finishLayers();
        effects::finish();
    });
    m.def("renderVolume",&volume::draw,py::arg("pos"),py::arg("size")=phys::Vec{4,4,4},
        py::arg("color")=Color{255,255,255},py::kw_only(),py::arg("density")=.8f,
        py::arg("noise")=.65f,py::arg("steps")=48,py::arg("offset")=phys::Vec{0,0,0},
        "Ray-march a bounded cloud after opaque geometry and before HUD.");
    m.def("setInstancing",[](bool on){
        requireGL();
        if (on!=instancing) { flushScene(); instancing=on; }
    },py::arg("on"));
    m.def("setGpuSkinning",[](bool on){
        requireGL();
#ifdef TRE_WEB_EXPERIMENT
        if(on)throw py::value_error("TRE WebGL experiment uses CPU skinning.");
#elif defined(TRE_EXPERIMENTAL_GLES30)
        if(on)throw py::value_error("TRE experimental GLES 3.0 uses CPU skinning only.");
#endif
        if (gpuSkinning==on) return;
        gpuSkinning=on;
        for (const auto& weak:g_models) if (auto m=weak.lock())
            if (m->player && !m->player->topology) m->player->upload=true;
    },py::arg("on"));
    m.def("setSmoothing",[](bool on){ smoothing=on; },py::arg("on"));
    m.def("smoothing",[](){ return smoothing; });
    m.def("_prepareGraphics",[](bool scale,bool rays){
        requireGL();
        if(scale)reconstruction::prepare();
        if(rays)rayGpu::prepare();
    });
    m.def("_profileEnabled",[](bool enabled){profileActive=enabled;profileRays=false;});
    m.def("_profileOverlayEnabled",[](bool enabled){profileOverlay=enabled;});
    m.def("setHudBatching",[](bool on){
        requireGL();
        if (!on) flushHud();
        hudBatching=on;
    },py::arg("on"));
    m.def("_networkTime",[](double value){
        if(value>=0 && std::isfinite(value))networkMs.store(value);
    });
    m.def("renderStats",[](){
        const auto& s=g_frameStage==FrameStage::Pending?lastStats:stats;
        py::dict d;
        d["cpuMs"]=s.cpuMs;
        d["gpuMs"]=s.gpuMs;
        d["physicsMs"]=physicsMs;
        d["networkMs"]=networkMs.load();
        d["collisionChecks"]=s.collisionChecks;
        d["objectLights"]=s.objectLights;
        d["culledLights"]=s.culledLights;
        d["cacheEvictions"]=resources::evictions.load();
        d["interpolatedFrames"]=s.interpolatedFrames;
        d["historyResets"]=s.historyResets;
        d["motionPasses"]=s.motionPasses;
        d["temporalFrames"]=s.temporalFrames;
        d["hudTextureBreaks"]=s.textureBreaks;
        d["hudStateBreaks"]=s.stateBreaks;
        d["hudCapacityBreaks"]=s.capacityBreaks;
        d["upscaleMs"]=s.upscaleMs;
        d["intermediateSwapMs"]=s.intermediateSwapMs;
        d["frameGenMs"]=s.frameGenMs;
        d["frameGenGpuMs"]=s.frameGenGpuMs;
        d["frameGenQuality"]=s.genQuality;
        d["motionObjects"]=s.motionObjects;
        d["parallelSorts"]=s.parallelSorts;
        d["shaderCacheHits"]=binaries::hits;
        d["shaderCacheWrites"]=binaries::writes;
        d["scriptMs"]=s.scriptMs;
        d["framePacingMs"]=s.framePacingMs;
        d["skippedFrames"]=s.skippedFrames;
        double real=0,present=0;
        py::list intervals;
        if(windows::current && !offscreenOnly){
            const auto& display=windows::get(windows::current).display;
            real=display.realFPS;present=display.presentFPS;
            for(int i=0;i<display.intervalCount;++i)intervals.append(display.intervals[i]);
        }
        d["realFPS"]=real;
        d["presentFPS"]=present;
        d["presentIntervalsMs"]=intervals;
        d["lightingMs"]=s.lightingMs;
        d["rayTracingMs"]=s.rayTracingMs;
        d["visibleModels"]=s.visibleModels;
        d["culledModels"]=s.culledModels;
        d["staticUploads"]=s.staticUploads;
        d["drawCalls"]=s.draws3D+s.hudDraws+s.cameraPasses;
        d["triangles"]=s.triangles+s.hudItems*2+s.cameraPasses;
        size_t bytes=0;
        for(auto& pair:metrics::bytes)bytes+=pair.second;
        d["textureMemoryMB"]=bytes/1048576.;
        d["cameraPasses"]=s.cameraPasses;
        d["draws3D"]=s.draws3D;
        d["shadowDraws"]=s.shadowDraws;
        d["shadowPixels"]=s.shadowPixels;
        d["instancedDraws"]=s.instancedDraws;
        d["instances"]=s.instances;
        d["hudDraws"]=s.hudDraws;
        d["hudItems"]=s.hudItems;
        d["gpuPoses"]=s.gpuPoses;
        d["cpuPoses"]=s.cpuPoses;
        d["poseBytes"]=s.poseBytes;
        if (stallTrace.enabled && stallTrace.last.frame) {
            const auto& t=stallTrace.last;
            d["frameMs"]=t.total;
            d["threadMs"]=t.cpu;
            d["sceneMs"]=t.ms[blue::StallTrace::Scene];
            d["swapMs"]=t.ms[blue::StallTrace::Swap];
            d["limitMs"]=t.ms[blue::StallTrace::Limit];
            d["eventsMs"]=t.ms[blue::StallTrace::Events];
            d["simulationMs"]=t.ms[blue::StallTrace::Simulation];
            d["presentMs"]=t.ms[blue::StallTrace::Present];
            d["flushMs"]=t.ms[blue::StallTrace::Flush];
            d["swapInterval"]=SDL_GL_GetSwapInterval();
        }
        return d;
    });
    m.def("windowMode",[](){ requireGL(); return win.mode; });
    m.def("windowMode",[](const std::string& mode, int width, int height, int refresh){
        requireGL(); requireWindowView("windowMode()"); requirePresentedWindow("windowMode()");
        win.change(mode,{width,height,refresh});
        updateWindowSize();
    },py::arg("mode"),py::arg("width")=0,py::arg("height")=0,py::arg("refresh")=0);
    m.def("toggleFullscreen",[](){ requireGL(); toggleFullscreen(); });
    m.def("windowSize",[](){ requireGL(); auto p=win.size(); return py::make_tuple(p[0],p[1]); });
    m.def("windowSize",[](int width,int height){
        requireGL(); requireWindowView("windowSize()");
        blue::Window::validate({width,height});
        if (win.mode=="exclusive") win.change("exclusive",{width,height,0});
        else {
            win.windowed();
            auto p=win.fit({width,height});
            SDL_SetWindowSize(g_window,p[0],p[1]);
        }
        updateWindowSize();
    },py::arg("width"),py::arg("height"));
    m.def("windowPosition",[](){ requireGL(); auto p=win.position(); return py::make_tuple(p[0],p[1]); });
    m.def("windowPosition",[](int x,int y){
        requireGL(); requireWindowView("windowPosition()"); win.windowed(); SDL_SetWindowPosition(g_window,x,y);
    },py::arg("x"),py::arg("y"));
    m.def("windowCenter",[](){
        requireGL(); requireWindowView("windowCenter()"); win.windowed();
        auto center=SDL_WINDOWPOS_CENTERED_DISPLAY(win.monitor());
        SDL_SetWindowPosition(g_window,center,center);
    });
    m.def("monitorCount",[](){ requireGL(); int n=SDL_GetNumVideoDisplays(); blue::Window::check(n); return n; });
    m.def("displayModes",[](int monitor){
        requireGL();
        py::list result;
        for (auto m:blue::Window::modes(monitor==-1 ? win.monitor() : monitor))
            result.append(py::make_tuple(m[0],m[1],m[2]));
        return result;
    },py::arg("monitor")=-1);
    m.def("windowMonitor",[](){ requireGL(); return win.monitor(); });
    m.def("windowMonitor",[](int index){
        requireGL(); requireWindowView("windowMonitor()");
        blue::Window::bounds(index);
        if (win.mode=="windowed") {
            auto center=SDL_WINDOWPOS_CENTERED_DISPLAY(index);
            SDL_SetWindowPosition(g_window,center,center);
        } else {
            win.change(win.mode,win.mode=="exclusive" ? win.exclusive : Mode{},index);
            updateWindowSize();
        }
    },py::arg("index"));
    m.def("windowLimits",[](Pair minimum,Pair maximum){
        requireGL(); requireWindowView("windowLimits()"); win.limits(minimum,maximum,win.ratio); updateWindowSize();
    },py::arg("minimum")=Pair{1,1},py::arg("maximum")=Pair{16384,16384});
    m.def("windowAspect",[](double ratio){
        requireGL(); requireWindowView("windowAspect()"); win.limits(win.minimum,win.maximum,ratio); updateWindowSize();
    },py::arg("ratio")=0.);
    m.def("windowResizable",[](){ requireGL(); return win.resizable; });
    m.def("windowResizable",[](bool on){
        requireGL(); requireWindowView("windowResizable()"); win.resizable=on;
        if (win.mode=="windowed") SDL_SetWindowResizable(g_window,SDL_bool(on));
    },py::arg("on"));
    m.def("windowBordered",[](){ requireGL(); return win.bordered; });
    m.def("windowBordered",[](bool on){
        requireGL(); requireWindowView("windowBordered()"); win.bordered=on;
        if (win.mode=="windowed") SDL_SetWindowBordered(g_window,SDL_bool(on));
    },py::arg("on"));
    m.def("windowOpacity",[](){
        requireGL(); float f=1; blue::Window::check(SDL_GetWindowOpacity(g_window,&f)); return f;
    });
    m.def("windowOpacity",[](double value){
        requireGL(); requireWindowView("windowOpacity()");
        if (!(value>=0 && value<=1)) throw py::value_error("Opacity must be in 0..1");
        blue::Window::check(SDL_SetWindowOpacity(g_window,float(value)));
    },py::arg("value"));
    m.def("windowAlwaysOnTop",[](bool on){
        requireGL(); requireWindowView("windowAlwaysOnTop()"); requirePresentedWindow("windowAlwaysOnTop()"); SDL_SetWindowAlwaysOnTop(g_window,SDL_bool(on));
    },py::arg("on"));
    m.def("windowIcon",[](const std::string& path){
        requireGL(); requireWindowView("windowIcon()");
        setWindowIcon(blue::loadImage(path,4096));
    },py::arg("path"));
    m.def("windowMaximize",[](){ requireGL(); requireWindowView("windowMaximize()"); requirePresentedWindow("windowMaximize()"); win.windowed(); SDL_MaximizeWindow(g_window); updateWindowSize(); });
    m.def("windowMinimize",[](){ requireGL(); requireWindowView("windowMinimize()"); requirePresentedWindow("windowMinimize()"); SDL_MinimizeWindow(g_window); });
    m.def("windowRestore",[](){ requireGL(); requireWindowView("windowRestore()"); requirePresentedWindow("windowRestore()"); SDL_RestoreWindow(g_window); updateWindowSize(); });
    m.def("windowShow",[](){ requireGL(); requireWindowView("windowShow()"); requirePresentedWindow("windowShow()"); SDL_ShowWindow(g_window); });
    m.def("windowHide",[](){ requireGL(); requireWindowView("windowHide()"); SDL_HideWindow(g_window); });
    m.def("windowFocus",[](){ requireGL(); requireWindowView("windowFocus()"); requirePresentedWindow("windowFocus()"); SDL_RaiseWindow(g_window); });
    m.def("windowTitle",[](const std::string& t){ requireGL(); requireWindowView("windowTitle()"); SDL_SetWindowTitle(g_window,t.c_str()); });
    m.def("windowColor",&engineWindowColor,py::arg("color")=std::make_tuple(0.0,0.0,0.0),
          "windowColor((r,g,b)): color of the window background (0-255); the screen is cleared with it automatically");
    m.def("_flip",&engineFlip);
    m.def("setFPS",&engineSetFPS,py::arg("fps").none()=py::none(),
          "setFPS(fps): limit in frames per second; 0 = no limit; no value = the default (vsync, the monitor refresh rate)");
#ifdef TRE_WEB_EXPERIMENT
    // The exported RAF scheduler implements caps without blocking the browser.
    m.def("_webFrameInterval",[](){return g_targetFps>0?1000.0/g_targetFps:0.0;});
#endif
    m.def("gpuName",&engineGpuName,"Name of the GPU that is really drawing (after start)");
    m.def("_versions",&engineVersions); //raw data for ver()

    //Render settings
    m.def("setShade",[](std::array<double,3> c){ finiteValues(c); for (int i=0; i<3; i++) g_shade[i]=(float)(c[i]*mul_color); },py::arg("color"));
    m.def("setWireframe",[](bool on){
#ifdef TRE_WEB_EXPERIMENT
        if(on)throw py::value_error("TRE WebGL2 wireframe rendering is not implemented.");
#elif defined(TRE_GLES_BACKEND)
        if(on)throw py::value_error("TRE wireframe is not available on the GLES backend.");
#endif
        g_wireframe=on;
    },py::arg("on"));

    m.def("keyDown", [](const std::string& key) { return engineKeyHeld(keyCode(key)); }, py::arg("key"));
    m.def("keyPressed", [](const std::string& key) { return frame.input.keys.test(keyCode(key)); }, py::arg("key"));
    m.def("mouseBTDown", [](py::object button) { return engineMouseHeld(mouseButton(button)); }, py::arg("button"));
    m.def("mouseBTPressed", [](py::object button) { return frame.input.buttons.test(mouseButton(button)); }, py::arg("button"));
    m.def("mousePos", []() { return std::make_tuple(frame.input.x, frame.input.y); });
    m.def("mouseScroll", []() { return std::make_tuple(frame.input.scrollX, frame.input.scrollY); });
    m.def("mousePosXY", &engineMousePosXY);
    m.def("controllers",[](){ requireGL(); return blue::inputDevices::controllers(); });
    m.def("controllerAxis",[](SDL_JoystickID id,const std::string& axis){ requireGL(); return blue::inputDevices::axis(id,axis); },py::arg("id"),py::arg("axis"));
    m.def("controllerDown",[](SDL_JoystickID id,const std::string& button){ requireGL(); return blue::inputDevices::down(id,button); },py::arg("id"),py::arg("button"));
    m.def("controllerPressed",[](SDL_JoystickID id,const std::string& button){ requireGL(); return blue::inputDevices::pressed(id,button); },py::arg("id"),py::arg("button"));
    m.def("controllerRumble",[](SDL_JoystickID id,double low,double high,Uint32 duration){ requireGL(); return blue::inputDevices::rumble(id,low,high,duration); },
        py::arg("id"),py::arg("low"),py::arg("high"),py::arg("duration_ms"));
    m.def("touchPoints",[](){ requireGL(); return blue::inputDevices::touchPoints(g_window); });
    m.def("touchGestures",[](){ requireGL(); return blue::inputDevices::touchGestures(g_window); });
    m.def("deviceSensors",[](){ requireGL(); return blue::inputDevices::deviceSensors(); });
    m.def("setSensor",[](SDL_SensorID id,bool enabled){ requireGL(); blue::inputDevices::setSensor(id,enabled); },py::arg("id"),py::arg("enabled"));
    m.def("sensorData",[](SDL_SensorID id){ requireGL(); return blue::inputDevices::sensorData(id); },py::arg("id"));
    m.def("controllerSensors",[](SDL_JoystickID id){ requireGL(); return blue::inputDevices::controllerSensors(id); },py::arg("id"));
    m.def("setControllerSensor",[](SDL_JoystickID id,const std::string& type,bool enabled){ requireGL(); blue::inputDevices::setControllerSensor(id,type,enabled); },py::arg("id"),py::arg("type"),py::arg("enabled"));
    m.def("controllerSensorData",[](SDL_JoystickID id,const std::string& type){ requireGL(); return blue::inputDevices::controllerSensorData(id,type); },py::arg("id"),py::arg("type"));
    m.def("_pollRaw",&engineRawEvents);
    m.def("_keyHeld",&engineKeyHeld,py::arg("scancode"));
    m.def("_scancode",&engineScancode,py::arg("name"));
    m.def("_mouseHeld",&engineMouseHeld,py::arg("button"));
    m.def("_mousePosXY",&engineMousePosXY);
    m.def("_ticks",[](){ return (double)SDL_GetPerformanceCounter()*1000.0/(double)SDL_GetPerformanceFrequency(); }); //ms, with decimals
    m.def("setMouseCap",&engineSetMouseCapture,py::arg("on"));
    m.def("mouseCap",&engineMouseCaptured);
    m.def("setMouseGrab",&engineSetMouseGrab,py::arg("on"));
    m.def("setMouseLock",&engineSetMouseLock,py::arg("on"),py::arg("restore").none()=py::none(),
          "Confine the mouse to the current window center. On release, restore=True returns to the saved position; restore=False leaves the cursor at the center, both free where supported.");
    m.def("mouseLock",[](){ requireGL(); return !offscreenOnly && centerLock.owns(g_window); });
    m.def("mouseGrab",[](){ requireGL(); return !offscreenOnly && SDL_GetWindowMouseGrab(g_window)==SDL_TRUE; });

    //Camera
    //Camera: called with values it sets them (camera.pos(0,0,5)), called without values it returns the current ones (camera.pos())
    auto camera=py::class_<Camera>(m,"Camera");
    m.def("_viewOffset",[](){ return cameraShake; });
    m.def("_cameraShake",[](double x,double y){ cameraShake={x,y}; });
    effects::bind(camera);
    camera.def("axes",[](Camera& cam){
        cam.follow();
        auto a=Attachment::cameraPose(cam).axes();
        for(double& v:a[2])v=-v;
        return std::make_tuple(vectorTuple(a[0]),vectorTuple(a[1]),vectorTuple(a[2]));
    }).def("move",[](Camera& cam,double x,double y,double z,bool rate){
        cam.follow();
        auto d=Attachment::cameraPose(cam).toWorld({x,y,z});
        auto p=cam.pos;
        for(int i=0;i<3;i++)p[i]+=d[i]*(rate?frame.delta:1.);
        cam.pos=finiteValues(p,"camera.move");
    },py::arg("x")=0.,py::arg("y")=0.,py::arg("z")=0.,py::arg("perSecond")=false);

    camera
        .def("point",[](Camera& c,py::handle distance,py::handle yaw,py::handle pitch){
            c.follow();
            return pointAt(Attachment::cameraPose(c),distance,yaw,pitch);
        },py::arg("distance").none(),py::arg("yaw").none()=0.,py::arg("pitch").none()=0.,
           "Return (x, y, z) along the view, with optional local yaw and pitch offsets in degrees.")
        .def("pos",[](Camera& c){ c.follow(); return std::make_tuple(c.pos[0],c.pos[1],c.pos[2]); })
        .def("pos",[](Camera& c,double x,double y,double z){ c.pos=finiteValues<3>({x,y,z},"camera.pos()"); },py::arg("x"),py::arg("y"),py::arg("z"))
        .def("pos",[](Camera& c,py::handle xyz){
            c.pos=finiteValues(argument<phys::Vec>(xyz,"camera.pos()","three numbers (x, y, z)"),"camera.pos()");
        },py::arg("xyz").none())
        .def("yaw",[](Camera& c){ c.follow(); return (float)wrapAngle(c.yaw); })
        .def("yaw",[](Camera& c,double degrees){ c.setYaw(checkAngle(degrees,"yaw")); },py::arg("degrees"))
        .def("pitch",[](Camera& c){ c.follow(); return (float)wrapAngle(c.pitch); })
        .def("pitch",[](Camera& c,double degrees){
                 double d=checkAngle(degrees,"pitch");
                 c.setPitch(d>180.0?d-360.0:d); },py::arg("degrees"))
        .def("roll",[](Camera& c){ c.follow(); return (float)wrapAngle(c.roll); })
        .def("fov",[](const Camera& c){ return c.fov; })
        .def("fov",[](Camera& c,double degrees){
                 if (!(float(degrees)>0.f && float(degrees)<180.f && std::isfinite(1.f/float(degrees)))){
                     std::ostringstream msg;
                     msg<<"fov must be a number greater than 0 and less than 180 degrees (got "<<degrees<<")";
                     throw py::value_error(msg.str().c_str());
                 }
                 c.fov=(float)degrees; c.dirty=true; },py::arg("degrees"))
        .def("rotate",[](Camera& c,double dyaw,double dpitch,double droll,bool free){
                 double y=checkTurn(dyaw,"yaw"), p=checkTurn(dpitch,"pitch"), r=checkTurn(droll,"roll");
                 c.rotate(y,p,r,free); },py::arg("yaw")=0.0,py::arg("pitch")=0.0,
                 py::arg("roll")=0.0,py::arg("free")=false)
        .def("attachTo",&Camera::attach,py::arg("target"),py::arg("distance")=0.,
             py::arg("yaw")=0.,py::arg("pitch")=0.,py::arg("rotation")="keep")
        .def("detach",[](Camera& c){ c.follow(); c.link.reset(); })
        .def("isAttached",[](Camera& c){ c.follow(); return bool(c.link); });
    m.attr("camera")=py::cast(&g_camera,py::rv_policy::reference);

    //Models
    auto modelClass=py::class_<Model>(m,"Model");
    bindGameplay(modelClass);
    modelClass.def("remove",&removeModel);
    bindStatic(m,modelClass);
    bindRenderControls(m,modelClass,camera);
    bindLights(modelClass);
    m.def("setLightLimit",[](int value){
        if(value<0 || value>LocalLights::capacity)throw py::value_error("TRE light limit must be 0..32.");
        lightLimit=value;
    },py::arg("count")=16);
    m.def("setLightCulling",[](bool on){lightCulling=on;},py::arg("on")=true);
    bindMaterials(modelClass);
    bindMeshEdit(modelClass);
    bindMeshDeform(modelClass);
    modelClass.def("replaceMesh",&replaceModelMesh,py::arg("source"),py::arg("keepMaterial")=true,
        "Share static geometry from a loaded model, retaining the receiving object and physics.");
    modelClass.def("reshapeSphere",[](Model& model,std::optional<double> radius,std::optional<int> segments,
                     std::optional<int> rings,std::optional<blue::Pixel> latitude,std::optional<blue::Pixel> longitude,
                     std::optional<bool> smoothNormals,std::optional<bool> inside){
        requireCopySource(model);
        if(!model.sphereOptions || (model.player && !model.player->skeleton().clips.empty()))
            throw py::value_error("TRE reshapeSphere requires a sphere without animation clips.");
        auto o=*model.sphereOptions;
        if(radius)o.radius=*radius;
        if(segments)o.segments=*segments;
        if(rings)o.rings=*rings;
        if(latitude)o.latitude=*latitude;
        if(longitude)o.longitude=*longitude;
        if(smoothNormals)o.smoothNormals=*smoothNormals;
        if(inside)o.inside=*inside;
        auto next=modularMesh(o);
        if(model.player)playingClips.erase(model.player.get());
        model.player.reset();
        model.data.skin.reset();
        model.data.mesh=std::move(next);
        model.sphereOptions=o;
        model.sphereMesh=o.full();
        model.meshEdited();
    },py::arg("radius")=py::none(),py::arg("segments")=py::none(),py::arg("rings")=py::none(),
       py::arg("latitude")=py::none(),py::arg("longitude")=py::none(),
       py::arg("smoothNormals")=py::none(),py::arg("inside")=py::none());
    modelClass.def("_face",[](Model& model,V3 target){
        model.follow();
        if(finiteValues(target)==model.data.pos)return;
        model.poseChanged();
        Attachment::face(model.data,target);
        if(!model.link)return;
        if(model.link->mode==Attachment::Keep)model.link->local=model.data.rot;
        else model.follow(0,nullptr,&model.data.rot);
    });
    modelClass.def("group",[](Model& model){
        requireCopySource(model);
        auto group=std::make_shared<ModelGroup>();
        group->seed=copyModel(model,model.data);
        return group;
    })
        .def("playSound",[](Model& model,py::handle sound,py::handle volume,bool loop,
                            double minDistance,double maxDistance) {
            return spatial::play(sound,volume,loop,spatial::source(&model,py::none(),minDistance,maxDistance));
        },py::arg("sound").none(),py::arg("volume").none()=1.0,py::arg("loop")=false,
          py::kw_only(),py::arg("minDistance")=1.0,py::arg("maxDistance")=50.0,
          "Follow this model with a positional sound until it ends or the model unloads.")
        .def("clone",&cloneModel,py::arg("pos")=py::none(),py::kw_only(),
             py::arg("rotation")=py::none(),py::arg("scale").none()=py::none(),py::arg("color")=py::none())
        .def("clone",[](Model& model,int count,phys::Vec step,std::optional<phys::Vec> pos,
                         std::optional<phys::Vec> rotation,py::object scale,std::optional<Color> color,bool local){
            if (count<0) throw py::value_error("TRE clone() needs a non-negative count.");
            auto g=std::make_shared<ModelGroup>();
            if (!count) return g;
            auto first=cloneModel(model,pos,rotation,scale,color);
            g->items=repeatModel(*first,count,step,local,first->data.pos);
            for(auto& p:g->items)p->owner=g;
            return g;
        },py::kw_only(),py::arg("count"),py::arg("step")=phys::Vec{},py::arg("pos")=py::none(),
          py::arg("rotation")=py::none(),py::arg("scale").none()=py::none(),py::arg("color")=py::none(),
          py::arg("local")=false)
        .def("instances",&makeInstances,py::arg("positions"),py::arg("rotations")=py::none(),
             py::arg("scales")=py::none(),py::arg("colors")=py::none(),py::kw_only(),py::arg("collision")=false)
        .def("collidesWith",[](Model& m,const ModelGroup& group){return group.collides(m);},py::arg("other"))
        .def("repeat",&repeatModel,py::arg("count"),py::arg("step")=py::none(),py::kw_only(),
             py::arg("local")=true,py::arg("start")=py::none())
        .def("attachTo",&Model::attach,py::arg("target"),py::arg("distance")=0.,
             py::arg("yaw")=0.,py::arg("pitch")=0.,py::arg("rotation")="copy")
        .def("detach",[](Model& m){ m.follow(); m.link.reset(); if(m.body)m.body->follow=nullptr; linkedBodies.erase(&m); })
        .def("isAttached",[](Model& m){ m.follow(); return bool(m.link); })
        .def("attachmentRotation",[](Model& m,const std::string& mode){
            if (!m.link) throw std::runtime_error("TRE call attachTo() first.");
            m.follow();
            if (m.link) { m.link->mode=Attachment::parse(mode); m.follow(); }
        },py::arg("rotation"))
        //Called with values they set them (model.pos(0,-1,-5)), called without values they return the current ones (model.pos())
        .def("pos",[](Model& md){ md.follow(); return std::make_tuple(md.data.pos[0],md.data.pos[1],md.data.pos[2]); })
        .def("pos",[](Model& md,double x,double y,double z){ md.poseChanged(); md.data.pos=finiteValues<3>({x,y,z},"model.pos()"); },
             py::arg("x"),py::arg("y"),py::arg("z"))
        .def("pos",[](Model& md,py::handle xyz){
            md.poseChanged(); md.data.pos=finiteValues(argument<phys::Vec>(xyz,"model.pos()","three numbers (x, y, z)"),"model.pos()");
        },py::arg("xyz").none())
        .def("scale",[](const Model& md){ return std::make_tuple(md.data.scale[0],md.data.scale[1],md.data.scale[2]); })
        .def("scale",[](Model& md,float x,float y,float z){
                 md.poseChanged(); md.data.scale={scaleFactor(x),scaleFactor(y),scaleFactor(z)}; },
             py::arg("x"),py::arg("y"),py::arg("z"))
        .def("scale",[](Model& md,const py::object& o){ md.poseChanged(); setScaleFrom(md.data,o); },py::arg("value").none()) //one number or (x,y,z)
        .def("rotation",[](Model& md){ md.follow(); return std::make_tuple(md.data.rot[0],md.data.rot[1],md.data.rot[2]); })
        //rotation angles go from 0 to 360 degrees (anything else is an error)
        .def("rotation",[](Model& md,double x,double y,double z){ md.orient(x,y,z); },
             py::arg("x"),py::arg("y"),py::arg("z"))
        .def("rotation",[](Model& md,py::handle xyz){
            const auto v=argument<phys::Vec>(xyz,"model.rotation()","three angles (x, y, z) in degrees");
            md.orient(v[0],v[1],v[2]);
        },py::arg("xyz").none())
        .def("point",[](Model& md,py::handle distance,py::handle yaw,py::handle pitch){
            md.follow();
            return pointAt(md.data,distance,yaw,pitch);
        },py::arg("distance").none(),py::arg("yaw").none()=0.,py::arg("pitch").none()=0.,
           "Return (x, y, z) in world space from local -Z. The distance ignores model scale.")
        .def("axes",[](Model& md){ md.follow();
                 const auto a=md.data.axes();
                 return std::make_tuple(vectorTuple(a[0]),vectorTuple(a[1]),vectorTuple(a[2])); })
        .def("move",[](Model& md,double x,double y,double z,bool local,bool perSecond){
                 const double step=perSecond?frame.delta:1.;
                 phys::Vec d={x*step,y*step,z*step};
                 if (local) d=md.data.toWorld(d);
                 const auto& p=md.data.pos;
                 md.poseChanged(); md.data.pos=finiteValues<3>({p[0]+d[0],p[1]+d[1],p[2]+d[2]},"model.move()"); },
             py::arg("x")=0.0,py::arg("y")=0.0,py::arg("z")=0.0,py::kw_only(),
             py::arg("local")=true,py::arg("perSecond")=false)
        //turns the model by these amounts (how much to turn, not angles: negative and bigger than 360 are fine); the rotation read stays from 0 to 360
        .def("rotate",[](Model& md,double x,double y,double z){ md.orient(x,y,z,true); },
             py::arg("x")=0.0,py::arg("y")=0.0,py::arg("z")=0.0)
        .def("smooth",[](const Model& item){ return item.data.smooth.value_or(smoothing); })
        .def("smooth",[](Model& item,std::optional<bool> on){ item.data.smooth=on; },py::arg("on").none())
        .def("transparent",[](const Model& md){ return md.data.transparent; })
        .def("transparent",[](Model& md,bool on){ md.data.transparent=on; },py::arg("on"))
        .def("color",[](const Model& md){ return vectorTuple(md.data.color); })
        .def("color",[](Model& md,const Color& rgb){ md.data.color=checkColor(rgb); },py::arg("color"))
        .def("lighting",[](Model& md,bool on){ md.data.lit=on; },py::arg("on"))
        .def("castShadow",[](Model& md,bool on){ md.data.castShadow=on; },py::arg("on"))
        .def("receiveShadow",[](Model& md,bool on){ md.data.receiveShadow=on; },py::arg("on"))
        .def("addPhysics",&Model::addPhysics,
             py::arg("body")="dynamic",py::arg("collider")="auto",py::arg("mass")=1.,
             py::arg("gravity")=true,py::arg("friction")=.5,py::arg("restitution")=0.,
             py::arg("sensor")=false,py::arg("size")=py::none(),py::arg("offset")=py::none())
        .def("removePhysics",&Model::removePhysics)
        .def("hasPhysics",[](const Model& m){ return bool(m.body); })
        .def("velocity",[](Model& m){ return vectorTuple(m.physics().velocity); })
        .def("velocity",[](Model& m,phys::Vec v){ m.physics().setVelocity(v); },py::arg("xyz"))
        .def("velocity",[](Model& m,double x,double y,double z){ m.physics().setVelocity({x,y,z}); },
             py::arg("x"),py::arg("y"),py::arg("z"))
        .def("angularVelocity",[](Model& m){ return vectorTuple(m.physics().angularVelocity()); })
        .def("angularVelocity",[](Model& m,phys::Vec v){ m.physics().setAngularVelocity(v); },py::arg("xyz"))
        .def("angularVelocity",[](Model& m,double x,double y,double z){ m.physics().setAngularVelocity({x,y,z}); },
             py::arg("x"),py::arg("y"),py::arg("z"))
        .def("rotationLocked",[](Model& m){ return m.physics().rotationLocked; })
        .def("rotationLocked",[](Model& m,bool on){ m.physics().lockRotation(on); },py::arg("on"))
        .def("airDrag",[](Model& m){return m.physics().airDrag;})
        .def("airDrag",[](Model& m,double n){auto& b=m.physics(); if(b.type!=phys::Type::Dynamic && n!=0)throw py::value_error("TRE airDrag requires a dynamic body."); b.airDrag=phys::validAirDrag(n);},py::arg("coefficient"))
        .def("force",[](Model& m){ return vectorTuple(m.physics().force); })
        .def("force",[](Model& m,phys::Vec v){ m.physics().setForce(v); },py::arg("xyz"))
        .def("applyImpulse",[](Model& m,phys::Vec v){ m.physics().impulse(v); },py::arg("xyz"))
        .def("gravity",[](Model& m){ return m.physics().gravity; })
        .def("gravity",[](Model& m,bool on){ m.physics().gravity=on; },py::arg("on"))
        .def("collision",[](Model& m){ return m.physics().collision; })
        .def("collision",[](Model& m,bool on){ m.physics().collision=on; },py::arg("on"))
        .def("collidesWith",[](Model& m,Model& other){ m.follow(); other.follow(); return m.physics().touches(other.physics()); },
             py::arg("other"))
        .def("isGrounded",[](Model& m){ syncLinkedBodies(); return physicsWorld.grounded(m.physics()); })
        .def("animations",[](const Model& m){
            std::vector<std::string> names;
            for (const auto& c:m.skeleton().clips) names.push_back(c.name);
            return names;
        })
        .def("addAnimation",[](Model& m,const std::string& name,const std::vector<py::dict>& frames,
                               const std::string& node){
            std::vector<anim::Frame> keys;
            keys.reserve(frames.size());
            for (auto& frame:frames) {
                anim::Frame k{};
                k.time=-1;
                for (auto [key,value]:frame) {
                    auto field=argument<std::string>(key,"model.addAnimation() key","time, pos, rotation or scale as a string");
                    const auto where="model.addAnimation().frames["+std::to_string(keys.size())+"]."+field;
                    if (field=="time") k.time=argument<double>(value,where.c_str(),"a time in seconds");
                    else if (field=="pos") k.pos=argument<anim::Vec>(value,where.c_str(),"three numbers (x, y, z)");
                    else if (field=="rotation") k.rotation=argument<anim::Vec>(value,where.c_str(),"three numbers (x, y, z)");
                    else if (field=="scale") k.scale=argument<anim::Vec>(value,where.c_str(),"three numbers (x, y, z)");
                    else throw py::value_error(("TRE "+where+" is unknown. Use time, pos, rotation or scale.").c_str());
                }
                keys.push_back(k);
            }
            m.animation().add(name,keys,node);
        },py::arg("name"),py::arg("frames"),py::arg("node")="@model")
        .def("playAnimation",[](Model& m,const std::string& name,bool loop,double speed,double fade,bool restart){
            auto& a=m.animation();
            a.play(name,loop,speed,fade,restart);
            playingClips.insert(&a);
        },py::arg("name"),py::arg("loop")=true,py::arg("speed")=1.,py::arg("fade")=0.,py::arg("restart")=false)
        .def("currentAnimation",[](Model& m){ return m.animation().current(); })
        .def("animationLength",[](Model& m,const std::string& name){ return m.animation().duration(name); },
             py::arg("name")="")
        .def("isAnimationPlaying",[](Model& m){ return m.animation().isPlaying(); })
        .def("pauseAnimation",[](Model& m){ m.animation().pause(); })
        .def("resumeAnimation",[](Model& m){
            auto& a=m.animation();
            a.resume();
            if (a.isPlaying()) playingClips.insert(&a);
        })
        .def("stopAnimation",[](Model& m){ m.animation().stop(); })
        .def("animationTime",[](Model& m){ return m.animation().position(); })
        .def("animationTime",[](Model& m,double s){ m.animation().seek(s); },py::arg("seconds"))
        .def("animationSpeed",[](Model& m){ return m.animation().rate(); })
        .def("animationSpeed",[](Model& m,double s){ m.animation().setSpeed(s); },py::arg("speed"))
        .def("animationAuto",[](Model& m){ return m.animation().automatic; })
        .def("animationAuto",[](Model& m,bool on){ m.animation().automatic=on; },py::arg("on"))
        .def("updateAnimation",[](Model& m,double dt){
            auto& a=m.animation();
            a.step(dt);
            a.manualStep=a.isPlaying();
        },py::arg("dt"))
        .def("nodes",[](const Model& m){
            std::vector<std::string> names;
            for (const auto& n:m.skeleton().nodes) names.push_back(n.name);
            return names;
        })
        .def("bones",[](const Model& m){
            std::vector<std::string> names;
            for (const auto& n:m.skeleton().nodes) if (n.joint) names.push_back(n.name);
            return names;
        })
        .def("nodeParent",[](const Model& m,const std::string& node){
            const auto& rig=m.skeleton();
            auto i=rig.find(node);
            return i ? rig.nodes[rig.nodes[i].parent].name : std::string();
        },py::arg("node"))
        .def("setNodeParent",[](Model& m,const std::string& node,const std::string& parent){
            m.animation().setParent(node,parent);
        },py::arg("node"),py::arg("parent"))
        .def("resetHierarchy",[](Model& m){ m.animation().resetHierarchy(); })
        .def("nodePosition",[](Model& m,const std::string& node){
            auto p=m.animation().nodePosition(node);
            return std::make_tuple(p[0],p[1],p[2]);
        },py::arg("node"))
        .def("setNode",[](Model& m,const std::string& node,anim::Vec pos,anim::Vec rotation,anim::Vec scale){
            m.animation().setNode(node,pos,rotation,scale);
        },py::arg("node"),py::arg("pos")=anim::Vec{},py::arg("rotation")=anim::Vec{},
           py::arg("scale")=anim::Vec{1,1,1})
        .def("resetNode",[](Model& m,const std::string& name){ m.animation().resetNode(name); },py::arg("node")="")
        .def("vertices",[](Model& m,bool posed){ return m.animation().vertices(posed); },py::arg("posed")=false)
        .def("triangles",[](Model& m){ return m.animation().triangles(); })
        .def("setVertex",[](Model& m,std::size_t i,anim::Vec v){
            m.animation().setVertex(i,v);
            m.meshEdited();
        },py::arg("index"),py::arg("pos"))
        .def("setVertices",[](Model& m,const std::vector<anim::Vec>& v){
            m.animation().setVertices(v);
            m.meshEdited();
        },py::arg("vertices"))
        .def("setMesh",[](Model& m,const std::vector<anim::Vec>& v,const std::vector<anim::Triangle>& faces,
                         const std::optional<std::vector<anim::UV>>& uv){
            auto& a=m.animation();
            if (m.data.material->batches.size()!=1) throw py::value_error("Replacement requires one material");
            a.setMesh(v,faces,uv);
            m.meshEdited();
        },py::arg("vertices"),py::arg("triangles"),py::arg("uv")=py::none())
        .def("resetMesh",[](Model& m){ m.animation().resetMesh(); m.meshEdited(); })
        .def("renderInstances",[](Model& m,const Triples& positions,const Angles& rotations,
                                  const Angles& scales,const Tints& colors,bool collision)->py::object {
            requireGL();
            if (collision) {
                auto group=makeInstances(m,positions,rotations,scales,colors,true);
                group->render();
                return py::cast(group);
            }
            validateInstances(positions,rotations,scales,colors);
            if (positions.empty()) return py::none();
            if (!m.data.mesh) throw std::runtime_error("TRE cannot use an unloaded model. Call tre.loadModel() again after unload() or quit().");
            m.refresh();
            m.syncPose();
            auto copy=m.data;
            if (!prepareView(copy)) return py::none();
            std::optional<DrawBasis> basis;
            for (std::size_t i=0;i<positions.size();++i) {
                instancePose(copy,i,positions,rotations,scales,colors);
                if (!basis || rotations || scales) basis.emplace(copy);
                basis->submit(copy,m.binding.get());
            }
            if (!lighting.enabled && !copy.ordered && !rayImage::active()) flushScene();
            return py::none();
        },py::arg("positions"),py::arg("rotations")=py::none(),
           py::arg("scales")=py::none(),py::arg("colors")=py::none(),py::kw_only(),py::arg("collision")=false)
        .def("render",&Model::render)
        .def("unload",&removeModel);

    bindGroups(m);
    m.def("loadModel",&engineLoadModel,
          py::arg("obj").none()="",py::arg("texture").none()="",
          py::arg("pos").none()=std::make_tuple(0.0,0.0,0.0),
          py::arg("scale").none()=1.0,
          py::arg("rotation").none()=std::make_tuple(0.0,0.0,0.0),
          py::arg("transparent")=py::none(),
          py::arg("color").none()=std::make_tuple(255,255,255),
          py::arg("normalMap")="",py::arg("lit")=true,py::arg("castShadow")=py::none(),py::arg("receiveShadow")=true,
          py::arg("smooth")=py::none(),
          py::kw_only(),py::arg("radius")=.5,py::arg("segments")=48,py::arg("rings")=24,
          py::arg("latitude")=blue::Pixel{-90,90},py::arg("longitude")=blue::Pixel{-180,180},
          py::arg("smoothNormals")=true,py::arg("inside")=false,
          "Load a model file or a built-in shape such as cube, sphere or cylinder.");

    m.def("loadText3D",&engineLoadText3D,
          py::arg("text"),py::arg("font"),
          py::arg("pos")=std::make_tuple(0.0,0.0,0.0),py::arg("scale")=1.0,
          py::arg("rotation")=std::make_tuple(0.0,0.0,0.0),py::arg("color")=std::make_tuple(255,255,255),
          py::kw_only(),py::arg("depth")=.1,py::arg("lit")=true,
          py::arg("castShadow")=py::none(),py::arg("receiveShadow")=true,
          "Create an extruded scalable text model. One font em equals one world unit.");

    //HUD: 2D images over the screen. Positions and sizes are in window pixels, (0,0) = top-left corner, y goes down (like mousePosXY)
    auto region=[](float x,float y,float w,float h){
        if(!(x>=0 && y>=0 && w>0 && h>0 && x+w<=1.000001f && y+h<=1.000001f))
            throw py::value_error("Expected normalized UV coordinates in [0,1].");
        return std::array<float,4>{x,y,w,h};
    };
    modelClass.def("region",[region](Model& m,float x,float y,float w,float h){m.data.uv=region(x,y,w,h);},
        py::arg("x"),py::arg("y"),py::arg("width"),py::arg("height"));
    py::class_<Hud>(m,"Hud")
        .def("shader",[](Hud& h,const std::optional<std::string>& source,HudShaderParams params){
            checkTextureThread();
            if(!h.data.texture && h.data.shape==blue::HudShape::Image)
                throw std::runtime_error("TRE cannot apply a shader to an unloaded HUD.");
            for(float v:params)if(!std::isfinite(v)||std::abs(v)>1.e6f)
                throw py::value_error("TRE HUD shader parameters must be finite and in [-1000000,1000000].");
            if(!source){h.data.shader.reset();h.data.shaderParams={};return;}
            if(source->empty() || source->size()>256*1024 || source->find('\0')!=std::string::npos)
                throw py::value_error("TRE HUD shader requires nonempty GLSL source up to 256 KiB without NUL bytes.");
            // Reusing the same source updates parameters without recompiling.
            auto next=h.data.shader;
            if(!next || next->source!=*source)next=acquireHudShader(*source);
            h.data.shader=std::move(next);
            h.data.shaderParams=params;
        },py::arg("source")=py::none(),py::arg("params")=HudShaderParams{},
        "Apply GLSL 330 vec4 hudColor(vec4 color,vec2 uv,vec4 params); None restores normal drawing.")
        .def("mask",[](Hud& h,py::handle value,const std::string& mode,bool invert){
            checkTextureThread();
            if(!h.data.texture && h.data.shape==blue::HudShape::Image)
                throw std::runtime_error("TRE cannot mask an unloaded HUD.");
            if(mode!="alpha" && mode!="luminance")
                throw py::value_error("TRE HUD mask mode must be alpha or luminance.");
            auto next=value.is_none()?std::shared_ptr<Canvas>{}:textureSource(value,false);
            h.maskSource=std::move(next);
            h.data.maskMode=h.maskSource?(mode=="alpha"?1:2)+(invert?2:0):0;
            h.data.maskStorage.reset();h.data.maskLive.reset();
            if(h.maskSource){h.data.maskLive=h.maskSource->image;h.data.maskRect=h.maskSource->rect;}
        },py::arg("source").none(),py::arg("mode")="alpha",py::arg("invert")=false)
        .def("texture",[](Hud& h,py::handle value){
            if(!h.data.texture && h.data.shape==blue::HudShape::Image)
                throw std::runtime_error("TRE cannot change an unloaded HUD.");
            h.source=textureSource(value,false);
            h.data.storage.reset();
            h.data.shape=blue::HudShape::Image;
            h.refresh();
        },py::arg("source"))
        .def("region",[region](Hud& m,float x,float y,float w,float h){m.data.uv=region(x,y,w,h);},
             py::arg("x"),py::arg("y"),py::arg("width"),py::arg("height"))
        .def("_sprite",[](Hud& m){
            m.refresh();
            auto h=std::make_shared<Hud>();
            h->data=m.data;h->source=m.source;h->maskSource=m.maskSource;
            forgetReleasedHuds();
            g_huds.push_back(h);
            return h;
        })
        .def("layer",[](Hud& h,const std::string& s){
            if(s=="background")h.data.layer=1;
            else if(s=="hud")h.data.layer=2;
            else if(s=="overlay")h.data.layer=3;
            else if(s=="auto")h.data.layer=0;
            else throw py::value_error("Expected background, hud, overlay or auto.");
        },py::arg("name"))
        .def("anchor",[](Hud& h,double x,double y){
            h.data.anchor=finiteValues<2>({x,y},"anchor");
        },py::arg("x"),py::arg("y"))
        .def("addPhysics",&Hud::addPhysics,
             py::arg("body")="dynamic",py::arg("collider")="auto",py::arg("mass")=1.,
             py::arg("gravity")=true,py::arg("friction")=.5,py::arg("restitution")=0.,
             py::arg("sensor")=false,py::arg("size")=py::none(),py::arg("offset")=py::none())
        .def("removePhysics",[](Hud& h){ h.sprite.reset(); })
        .def("hasPhysics",[](const Hud& m){ return bool(m.sprite); })
        .def("velocity",[](Hud& m){ return hudPhysics::pair(m.physics().velocity); })
        .def("velocity",[](Hud& m,blue::Pixel v){ m.physics().setVelocity(hudPhysics::vec(v)); },py::arg("xy"))
        .def("velocity",[](Hud& m,double x,double y){ m.physics().setVelocity({x,y,0}); },
             py::arg("x"),py::arg("y"))
        .def("angularVelocity",[](Hud& m){ return -m.physics().angularVelocity()[2]; })
        .def("angularVelocity",[](Hud& m,double degrees){ m.physics().setAngularVelocity({0,0,-degrees}); },
             py::arg("degrees"))
        .def("rotationLocked",[](Hud& m){ return m.physics().rotationLocked; })
        .def("rotationLocked",[](Hud& m,bool on){ m.physics().lockRotation(on); },py::arg("on"))
        .def("airDrag",[](Hud& m){return m.physics().airDrag;})
        .def("airDrag",[](Hud& m,double n){auto& b=m.physics(); if(b.type!=phys::Type::Dynamic && n!=0)throw py::value_error("TRE airDrag requires a dynamic body."); b.airDrag=phys::validAirDrag(n);},py::arg("coefficient"))
        .def("force",[](Hud& m){ return hudPhysics::pair(m.physics().force); })
        .def("force",[](Hud& m,blue::Pixel v){ m.physics().setForce(hudPhysics::vec(v)); },py::arg("xy"))
        .def("applyImpulse",[](Hud& m,blue::Pixel v){ m.physics().impulse(hudPhysics::vec(v)); },py::arg("xy"))
        .def("gravity",[](Hud& m){ return m.physics().gravity; })
        .def("gravity",[](Hud& m,bool on){ m.physics().gravity=on; },py::arg("on"))
        .def("collision",[](Hud& m){ return m.physics().collision; })
        .def("collision",[](Hud& m,bool on){ m.physics().collision=on; },py::arg("on"))
        .def("collisionLayer",[](Hud& m,uint32_t bits){ m.physics().layer=bits; },py::arg("bits"))
        .def("collisionMask",[](Hud& m,uint32_t bits){ m.physics().mask=bits; },py::arg("bits"))
        .def("collidesWith",[](Hud& m,Hud& other){ m.physics(); other.physics(); m.sprite->sync(); other.sprite->sync(); return m.physics().touches(other.physics()); },
             py::arg("other"))
        .def("isGrounded",[](Hud& m){ hudPhysics::sync(); return hudPhysics::world.grounded(m.physics()); })
        //Called with values they set them (hud.pos(10,20)), called without values they return the current ones (hud.pos())
        .def("pos",[](const Hud& h){ return std::make_tuple(h.data.pos[0],h.data.pos[1]); })
        .def("pos",[](Hud& h,double x,double y){ h.data.pos=hudPixels({x,y}); },py::arg("x"),py::arg("y"))
        .def("pos",[](Hud& h,py::handle xy){
            h.data.pos=hudPixels(argument<blue::Pixel>(xy,"hud.pos()","two pixel coordinates (x, y)"));
        },py::arg("xy").none())
        //size in pixels (it starts as the size of the image)
        .def("size",[](Hud& h){ h.refresh(); return std::make_tuple(h.data.size[0],h.data.size[1]); })
        .def("size",[](Hud& h,double w,double hgt){
                 h.data.size=hudPixels({w,hgt},true); h.naturalSize=false; },py::arg("width"),py::arg("height"))
        .def("size",[](Hud& h,py::handle wh){
            h.data.size=hudPixels(argument<blue::Pixel>(wh,"hud.size()","two pixel dimensions (width, height)"),true); h.naturalSize=false;
        },py::arg("wh").none())
        .def("rotation",[](const Hud& h){ return h.data.rot; })
        .def("rotation",[](Hud& h,double degrees,const std::optional<blue::Pixel>& pivot){
                 setHudRotation(h.data, degrees, pivot);
             },py::arg("degrees"),py::arg("pivot")=py::none(),
             "Set an absolute HUD angle in degrees from 0 to 360, counterclockwise.")
        .def("pivot",[](const Hud& h){ return std::make_tuple(h.data.pivot[0],h.data.pivot[1]); })
        .def("pivot",[](Hud& h,blue::Pixel p){ h.data.setPivot(p); },py::arg("pivot"),
             "Set the rotation pivot as fractions of width and height. The default is (0.5, 0.5).")
        .def("opacity",[](const Hud& h){ return h.data.opacity; })
        .def("opacity",[](Hud& h,double value){ h.data.opacity=hudOpacity(value); },py::arg("value"))
        .def("smooth",[](const Hud& item){ return item.data.smooth.value_or(smoothing); })
        .def("smooth",[](Hud& item,std::optional<bool> on){ item.data.smooth=on; },py::arg("on").none())
        .def("transparent",[](const Hud& h){ return h.data.transparent; })
        .def("transparent",[](Hud& h,bool on){ h.data.transparent=on; },py::arg("on"))
        .def("move",[](Hud& h,double x,double y){ h.data.pos=hudPixels({h.data.pos[0]+x,h.data.pos[1]+y}); },py::arg("x")=0.0,py::arg("y")=0.0)
        .def("rotate",[](Hud& h,double degrees,const std::optional<blue::Pixel>& pivot){
                 const double delta = wrapAngle(checkTurn(degrees,"rotate"));
                 setHudRotation(h.data, wrapAngle(h.data.rot+delta), pivot);
             },py::arg("degrees"),py::arg("pivot")=py::none(),
             "Turn by a signed number of degrees. Positive turns are counterclockwise.")
        .def("color",[](const Hud& h){ return vectorTuple(h.data.color); })
        .def("color",[](Hud& h,const Color& rgb){ h.data.color=checkColor(rgb); },py::arg("color"))
        .def("points",[](const Hud& h) {
                 const auto p = h.data.points();
                 auto pair = [](blue::Pixel point){ return py::make_tuple(point[0], point[1]); };
                 if (p.size() == 2) return py::make_tuple(pair(p[0]), pair(p[1]));
                 return py::make_tuple(pair(p[0]), pair(p[1]), pair(p[2]));
             }, "Get the current screen coordinates of the line endpoints or polygon vertices.")
        .def("points",[](Hud& h,const blue::HudPoints& points){ h.data.setPoints(points); },py::arg("points"))
        .def("thickness",[](const Hud& h){ return h.data.thickness(); })
        .def("thickness",[](Hud& h,double value){ h.data.setThickness(value); },py::arg("value"))
        .def("imageSize",[](Hud& h){ h.refresh(); return std::make_tuple(h.data.imgW,h.data.imgH); })
        // Apply the new attributes together before drawing. None keeps the existing value.
        .def("render",[](Hud& h,const std::optional<blue::Pixel>& pos,const std::optional<blue::Pixel>& size,
                         const std::optional<double>& rotation,const std::optional<double>& opacity,
                         const std::optional<bool>& transparent,const std::optional<Color>& color,
                         const std::optional<blue::HudPoints>& points,const std::optional<double>& thickness,
                         const std::optional<blue::Pixel>& pivot){
                 h.refresh();
                 auto next = h.data;
                 updateHudBounds(next, pos, size, rotation, points, thickness, pivot);
                 if (color) next.color = checkColor(*color);
                 if (opacity) next.opacity = hudOpacity(*opacity);
                 if (transparent) next.transparent = *transparent;
                 if (size) h.naturalSize=false;
                 h.data = next;
                 h.render(); },
             py::arg("pos")=py::none(),py::arg("size")=py::none(),py::arg("rotation")=py::none(),
             py::arg("opacity")=py::none(),py::arg("transparent")=py::none(),py::arg("color")=py::none(),
             py::arg("points").none()=py::none(),py::arg("thickness")=py::none(),py::arg("pivot")=py::none())
        .def("renderInstances",&Hud::renderInstances,py::arg("positions"),
             py::arg("rotations")=py::none(),py::arg("sizes")=py::none(),
             py::arg("colors")=py::none(),py::arg("opacities")=py::none(),py::kw_only(),
             py::arg("scales")=py::none(),py::arg("pivots")=py::none(),
             "Batch copies of one HUD in pixel coordinates without changing its transform or physics.")
        .def("unload",&Hud::unload);

    m.def("_renderGroup",[](const std::vector<std::shared_ptr<Hud>>& items,double x,double y){
        requireGL();
        for(auto& h:items){
            h->refresh();
            auto data=h->data;
            data.pos[0]+=x; data.pos[1]+=y;
            drawHud(data,true);
        }
        if(!hudBatching)flushHud();
    });
    m.def("renderHuds",[](const std::vector<std::shared_ptr<Hud>>& items) {
        requireGL();
        for (auto& h:items) if (!h) throw py::type_error("Expected HUD objects");
        for (auto& h:items) { h->refresh(); drawHud(h->data,true); }
        if (!hudBatching) flushHud();
    },py::arg("items"));
    m.def("loadHud",&engineLoadHud,
          py::arg("image").none(),
          py::arg("pos").none()=py::none(),
          py::arg("size").none()=py::none(),
          py::arg("rotation")=0.0,
          py::arg("opacity")=1.0,
          py::arg("transparent")=true,
          py::arg("color").none()=std::make_tuple(255,255,255),
          py::arg("points").none()=py::none(),
          py::arg("thickness")=py::none(),
          py::arg("pivot")=py::none(),
          py::arg("smooth")=py::none(),
          "Load a HUD image or shape. Rotation is in degrees around the center or a normalized pivot.");
#ifdef TRE_EMBED_NET
    m.attr("_netBytes")=py::bytes(reinterpret_cast<const char*>(treNetSource),sizeof(treNetSource)-1);
#endif
    py::module_::import_("builtins").attr("exec")(reinterpret_cast<const char*>(hanaSource),m.attr("__dict__"));
}
