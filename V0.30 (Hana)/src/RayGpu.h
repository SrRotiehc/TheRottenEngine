#pragma once
// Included after RayTrace.h and the TRE OpenGL function table.
// Opt-in bounded full triangle tests in a GLSL 3.3 fragment draw.
namespace rayGpu {
namespace rt=blue::raytrace;
inline constexpr std::size_t maxTriangles=128;
inline constexpr std::uint64_t maxWork=16000000;
inline void validate(const rt::Settings& s,std::size_t count){
    if(s.samples!=1 || s.width>512 || s.height>512 || s.bounces>2 ||
       count>maxTriangles ||
       std::uint64_t(s.width)*s.height*std::max(std::size_t(1),count)*(s.bounces+1)*(s.shadows?2:1)>maxWork)
        throw std::invalid_argument("TRE GPU ray tracing supports 512 per side, single sample, 2 bounces, 128 triangles and 16 million worst-case triangle tests.");
}
struct Resources {
    GLuint prog=0,quad=0,data=0;
    std::uint64_t revision=0;
    int rows=0;
    void reset(){
        if(prog)gl.DeleteProgram(prog);
        if(quad)gl.DeleteVertexArrays(1,&quad);
        if(data)releaseTextures(1,&data);
        *this={};
    }
};
inline Resources cache;
inline std::vector<std::uint8_t> render(const std::vector<rt::Triangle>& triangles,
                                        const rt::Camera& camera,const rt::Settings& s,
                                        std::shared_ptr<Canvas>* texture=nullptr,std::uint64_t revision=0){
    validate(s,triangles.size());
#if defined(TRE_GLES_BACKEND) || defined(TRE_WEB_EXPERIMENT)
    throw std::runtime_error("TRE GPU ray tracing requires desktop OpenGL 3.3; use CPU backend on supported platforms.");
#else
    // Positions bounded well within float range; CPU supports larger scenes.
    if(camera.farDepth>1000000 || camera.halfHeight>10000)
        throw std::invalid_argument("TRE GPU ray tracing requires far depth <= 1000000 and finite projection.");
    std::vector<float> rows;
    const bool upload=!revision || cache.revision!=revision;
    if(upload)rows.reserve(std::max(std::size_t(1),triangles.size())*32);
    auto push=[&](rt::Vec v,double w=0){
        for(double x:v){
            if(!std::isfinite(x)||std::abs(x)>1000000)throw std::invalid_argument("TRE GPU ray tracing coordinate exceeds float scene limit.");
            rows.push_back(float(x));
        }
        rows.push_back(float(w));
    };
    if(upload)for(const auto& t:triangles){
        push(t.a);push(t.b);push(t.c);push(t.na);push(t.nb);push(t.nc);
        push(t.material.color,t.material.reflectivity);
        push({double(t.material.lit),double(t.material.casts),double(t.material.receives)});
    }
    if(upload && rows.empty())rows.resize(32);
    static constexpr const char* fragment=R"GLSL(#version 330 core
// Explicit brute-force Whitted rays, no raster depth/screen-space samples.
// One triangle per row; columns: a,b,c,na,nb,nc,color+reflection, flags.
uniform sampler2D triangles;
uniform int count;
uniform vec2 imageSize;
uniform vec3 origin, cameraRight, cameraUp, cameraForward;
uniform float halfHeight, nearDepth, farDepth;
uniform vec3 light, background;
uniform float ambient;
uniform bool shadows,textureOutput;
uniform int bounces;
out vec4 rgba;

vec4 field(int i,int j){return texelFetch(triangles,ivec2(j,i),0);}
struct Hit {int index;float t;vec2 uv;vec3 geometric;};
bool intersect(vec3 o,vec3 d,int i,float minT,float maxT,out Hit h){
    vec3 a=field(i,0).xyz,e1=field(i,1).xyz-a,e2=field(i,2).xyz-a;
    vec3 p=cross(d,e2);
    float det=dot(e1,p);
    if(abs(det)<1e-8)return false;
    vec3 s=o-a;
    float u=dot(s,p)/det;
    if(u<0.0||u>1.0)return false;
    vec3 q=cross(s,e1);
    float v=dot(d,q)/det;
    if(v<0.0||u+v>1.0)return false;
    float t=dot(e2,q)/det;
    if(t<minT||t>=maxT)return false;
    vec3 g=normalize(cross(e1,e2));
    h=Hit(i,t,vec2(u,v),dot(g,d)>0.0?-g:g);
    return true;
}
Hit closest(vec3 o,vec3 d,float lo,float hi,bool shadow){
    Hit best=Hit(-1,hi,vec2(0.0),vec3(0.0));
    for(int i=0;i<count;++i){
        if(shadow&&field(i,7).y<0.5)continue;
        Hit h;
        if(intersect(o,d,i,lo,best.t,h)){
            best=h;
            if(shadow)break;
        }
    }
    return best;
}
vec3 trace(vec3 o,vec3 d,float lo,float hi){
    vec3 result=vec3(0.0),throughput=vec3(1.0);
    for(int bounce=0;bounce<=bounces;++bounce){
        Hit h=closest(o,d,lo,hi,false);
        if(h.index<0){result+=throughput*background;break;}
        int i=h.index;
        vec3 p=o+d*h.t;
        vec3 n=field(i,3).xyz*(1.0-h.uv.x-h.uv.y)+field(i,4).xyz*h.uv.x+field(i,5).xyz*h.uv.y;
        n=length(n)>1e-8?normalize(n):h.geometric;
        if(dot(n,h.geometric)<0.0)n=-n;
        vec4 material=field(i,6),flags=field(i,7);
        float brightness=1.0;
        float bias=max(1e-4,abs(h.t)*1e-6);
        if(flags.x>0.5){
            float diffuse=max(0.0,dot(n,light));
            if(shadows&&flags.z>0.5&&diffuse>0.0&&closest(p+h.geometric*bias,light,bias,farDepth,true).index>=0)diffuse=0.0;
            brightness=ambient+(1.0-ambient)*diffuse;
        }
        float reflection=bounce<bounces?material.a:0.0;
        result+=throughput*material.rgb*brightness*(1.0-reflection);
        if(reflection<=0.0)break;
        throughput*=reflection;
        d=normalize(reflect(d,n));
        o=p+h.geometric*bias*(dot(d,h.geometric)>0.0?1.0:-1.0);
        lo=bias;hi=farDepth;
    }
    return result;
}
void main(){
    vec2 q=(2.0*gl_FragCoord.xy/imageSize-1.0)*halfHeight;
    if(textureOutput)q.y=-q.y;
    q.x*=imageSize.x/imageSize.y;
    vec3 d=normalize(cameraForward+q.x*cameraRight+q.y*cameraUp);
    float axial=dot(cameraForward,d);
    rgba=vec4(clamp(trace(origin,d,nearDepth/axial,farDepth/axial),0.0,1.0),1.0);
}
)GLSL";
    // Restore caller framebuffer, shader,
    // texture/sampler, VAO, viewport, polygon and pixel transfer state.
    struct State {
        GLint read,draw,viewport[4],program,vao,active,texture,sampler,polygon[2],
            pack,unpack,packBuffer,unpackBuffer,packRow,unpackRow,packSkipRows,packSkipPixels,unpackSkipRows,unpackSkipPixels,unpackSwap;
        static constexpr auto caps(){return std::array<GLenum,8>{GL_BLEND,GL_DEPTH_TEST,GL_SCISSOR_TEST,GL_CULL_FACE,GL_STENCIL_TEST,GL_DITHER,GL_FRAMEBUFFER_SRGB,GL_RASTERIZER_DISCARD};}
        std::array<GLint,8> enabled{};

        State(){
            glGetIntegerv(GL_READ_FRAMEBUFFER_BINDING,&read);
            glGetIntegerv(GL_DRAW_FRAMEBUFFER_BINDING,&draw);
            glGetIntegerv(GL_VIEWPORT,viewport);
            glGetIntegerv(GL_CURRENT_PROGRAM,&program);
            glGetIntegerv(GL_VERTEX_ARRAY_BINDING,&vao);
            glGetIntegerv(GL_ACTIVE_TEXTURE,&active);
            gl.ActiveTexture(GL_TEXTURE0);
            glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture);
            glGetIntegerv(GL_SAMPLER_BINDING,&sampler);
            glGetIntegerv(GL_POLYGON_MODE,polygon);
            glGetIntegerv(GL_PACK_ALIGNMENT,&pack);
            glGetIntegerv(GL_UNPACK_ALIGNMENT,&unpack);
            glGetIntegerv(GL_PIXEL_PACK_BUFFER_BINDING,&packBuffer);
            glGetIntegerv(GL_PIXEL_UNPACK_BUFFER_BINDING,&unpackBuffer);
            glGetIntegerv(GL_PACK_ROW_LENGTH,&packRow);
            glGetIntegerv(GL_UNPACK_ROW_LENGTH,&unpackRow);
            glGetIntegerv(GL_PACK_SKIP_ROWS,&packSkipRows);
            glGetIntegerv(GL_PACK_SKIP_PIXELS,&packSkipPixels);
            glGetIntegerv(GL_UNPACK_SKIP_ROWS,&unpackSkipRows);
            glGetIntegerv(GL_UNPACK_SKIP_PIXELS,&unpackSkipPixels);
            glGetIntegerv(GL_UNPACK_SWAP_BYTES,&unpackSwap);
            auto values=caps();
            for(std::size_t i=0;i<values.size();++i){glGetIntegerv(values[i],&enabled[i]);glDisable(values[i]);}
            glPolygonMode(GL_FRONT_AND_BACK,GL_FILL);
            gl.BindBuffer(GL_PIXEL_PACK_BUFFER,0);gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER,0);
            glPixelStorei(GL_PACK_ALIGNMENT,1);glPixelStorei(GL_UNPACK_ALIGNMENT,1);
            glPixelStorei(GL_PACK_ROW_LENGTH,0);glPixelStorei(GL_UNPACK_ROW_LENGTH,0);
            glPixelStorei(GL_PACK_SKIP_ROWS,0);glPixelStorei(GL_PACK_SKIP_PIXELS,0);
            glPixelStorei(GL_UNPACK_SKIP_ROWS,0);glPixelStorei(GL_UNPACK_SKIP_PIXELS,0);
            glPixelStorei(GL_UNPACK_SWAP_BYTES,0);
            gl.BindSampler(0,0);
        }
        ~State(){
            gl.BindFramebuffer(GL_READ_FRAMEBUFFER,GLuint(read));
            gl.BindFramebuffer(GL_DRAW_FRAMEBUFFER,GLuint(draw));
            glViewport(viewport[0],viewport[1],viewport[2],viewport[3]);
            gl.UseProgram(GLuint(program));gl.BindVertexArray(GLuint(vao));
            glBindTexture(GL_TEXTURE_2D,GLuint(texture));gl.BindSampler(0,GLuint(sampler));
            gl.ActiveTexture(GLenum(active));
            glPolygonMode(GL_FRONT_AND_BACK,GLenum(polygon[0]));
            auto values=caps();
            for(std::size_t i=0;i<values.size();++i)if(enabled[i])glEnable(values[i]);else glDisable(values[i]);
            gl.BindBuffer(GL_PIXEL_PACK_BUFFER,GLuint(packBuffer));gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER,GLuint(unpackBuffer));
            glPixelStorei(GL_PACK_ALIGNMENT,pack);glPixelStorei(GL_UNPACK_ALIGNMENT,unpack);
            glPixelStorei(GL_PACK_ROW_LENGTH,packRow);glPixelStorei(GL_UNPACK_ROW_LENGTH,unpackRow);
            glPixelStorei(GL_PACK_SKIP_ROWS,packSkipRows);glPixelStorei(GL_PACK_SKIP_PIXELS,packSkipPixels);
            glPixelStorei(GL_UNPACK_SKIP_ROWS,unpackSkipRows);glPixelStorei(GL_UNPACK_SKIP_PIXELS,unpackSkipPixels);
            glPixelStorei(GL_UNPACK_SWAP_BYTES,unpackSwap);
        }
    } state;
    if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE GPU ray renderer requires clean OpenGL state.");
    if(!cache.prog)cache.prog=Pipeline::makeProgram(R"GLSL(#version 330 core
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.0-1.0,0,1);}
)GLSL",fragment);
    if(!cache.quad)gl.GenVertexArrays(1,&cache.quad);
    auto output=outputPool::acquire(s.width,s.height);
    if(!cache.data)glGenTextures(1,&cache.data);
    glBindTexture(GL_TEXTURE_2D,cache.data);
    if(upload){
        cache.revision=0;
        int count=int(std::max(std::size_t(1),triangles.size()));
        if(count!=cache.rows){
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
            glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA32F,8,count,0,GL_RGBA,GL_FLOAT,rows.data());
            metrics::bytes[cache.data]=size_t(count)*128;
        }else glTexSubImage2D(GL_TEXTURE_2D,0,0,0,8,count,GL_RGBA,GL_FLOAT,rows.data());
        if(glGetError()!=GL_NO_ERROR){cache.rows=0;throw std::runtime_error("TRE ray geometry upload failed.");}
        cache.rows=count;cache.revision=revision;
    }
    gl.UseProgram(cache.prog);gl.BindVertexArray(cache.quad);
    auto location=[&](const char* n){return gl.GetUniformLocation(cache.prog,n);};
    auto ui=[&](const char* n,int v){gl.Uniform1i(location(n),v);};
    auto uf=[&](const char* n,double v){gl.Uniform1f(location(n),float(v));};
    auto v3=[&](const char* n,rt::Vec v){gl.Uniform3f(location(n),float(v[0]),float(v[1]),float(v[2]));};
    ui("textureOutput",texture!=nullptr);
    ui("triangles",0);ui("count",int(triangles.size()));ui("shadows",s.shadows);ui("bounces",s.bounces);
    gl.Uniform2f(location("imageSize"),float(s.width),float(s.height));
    v3("origin",camera.origin);v3("cameraRight",camera.right);v3("cameraUp",camera.up);v3("cameraForward",camera.forward);
    uf("halfHeight",camera.halfHeight);uf("nearDepth",camera.nearDepth);uf("farDepth",camera.farDepth);
    v3("light",rt::unit(s.light));v3("background",s.background);uf("ambient",s.ambient);
    glViewport(0,0,s.width,s.height);glDrawArrays(GL_TRIANGLES,0,3);
    if(texture){
        if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE GPU ray rendering failed.");
        *texture=std::move(output);
        return {};
    }
    std::vector<std::uint8_t> rgba(std::size_t(s.width)*s.height*4);
    glReadPixels(0,0,s.width,s.height,GL_RGBA,GL_UNSIGNED_BYTE,rgba.data());
    if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE GPU ray renderer OpenGL draw/readback failed.");
    const std::size_t row=std::size_t(s.width)*4;
    for(int y=0;y<s.height/2;++y)
        std::swap_ranges(rgba.begin()+y*row,rgba.begin()+(y+1)*row,rgba.begin()+(s.height-1-y)*row);
    return rgba;
#endif
}
} // namespace rayGpu
