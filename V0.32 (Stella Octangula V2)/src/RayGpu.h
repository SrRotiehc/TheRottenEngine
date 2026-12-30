#pragma once
// Included after RayTrace.h and the TRE OpenGL function table.
#include "RayHardware.h"
#include "RayShader.h"
namespace rayGpu {
namespace rt=blue::raytrace;
namespace hw=blue::hardware;
inline void validate(const rt::Settings& s,std::size_t count){
    if(s.samples!=1 || s.bounces>2 || count>rt::maxTriangles)
        throw std::invalid_argument("TRE GPU rays require one sample, up to 2 bounces and at most 200000 triangles.");
}
// Sorted triangle records followed by two RGBA32F texels per BVH node.
// A preorder escape link lets a fragment traverse without a deep GPU stack.
struct Tree {
    const std::vector<rt::Triangle>& triangles;
    std::vector<std::size_t> order;
    std::vector<hw::Row> rows;
    // Separate large enclosing surfaces before splitting dense small meshes.
    explicit Tree(const std::vector<rt::Triangle>& input):triangles(input),order(input.size()),rows(8*input.size()){
        std::iota(order.begin(),order.end(),0);
        if(!input.empty())build(0,input.size());
        for(size_t i=0;i<order.size();++i)hw::pack(input[order[i]],rows.data()+i*8);
    }
    void build(size_t first,size_t end,int depth=0){
        const auto& seed=triangles[order[first]];
        auto lo=seed.a,hi=seed.a;
        for(size_t i=first;i<end;++i){
            const auto& t=triangles[order[i]];
            for(int k=0;k<3;++k){
                lo[k]=std::min({lo[k],t.a[k],t.b[k],t.c[k]});
                hi[k]=std::max({hi[k],t.a[k],t.b[k],t.c[k]});
            }
        }
        auto a=hw::row(lo),b=hw::row(hi);
        int axis=0;
        for(int k=0;k<3;++k){
            if(hi[k]-lo[k]>hi[axis]-lo[axis])axis=k;
            float pad=1e-6f*(1+std::max(std::abs(a[k]),std::abs(b[k])));
            a[k]-=pad;b[k]+=pad;
        }
        auto node=rows.size();rows.push_back(a);rows.push_back(b);
        if(end-first<=4){
            rows[node][3]=float(first+1);rows[node+1][3]=float(end-first);
            return;
        }
        auto mid=(first+end)/2;
        auto center=[&](size_t i){const auto& t=triangles[i];return t.a[axis]+t.b[axis]+t.c[axis];};
        // A floor that spans the scene can otherwise expand both children
        // all the way to a leaf. Peel these outliers only near the root.
        bool split=false;
        if(depth<4 && end-first>=16){
            double limit=(hi[axis]-lo[axis])*.5;
            auto at=std::partition(order.begin()+first,order.begin()+end,[&](size_t i){
                const auto& t=triangles[i];
                return std::max({t.a[axis],t.b[axis],t.c[axis]})-
                       std::min({t.a[axis],t.b[axis],t.c[axis]})<limit;
            });
            auto cut=size_t(at-order.begin());
            if(cut>first && cut<end && end-cut<=(end-first)/8){mid=cut;split=true;}
        }
        if(!split)std::nth_element(order.begin()+first,order.begin()+mid,order.begin()+end,
            [&](size_t x,size_t y){return center(x)<center(y);});
        build(first,mid,depth+1);build(mid,end,depth+1);
        rows[node+1][3]=float(rows.size());
    }
};
// Overlay diffuse UVs in the unused w components of position/normal rows.
// Slot zero is untextured. Maps refer to queued frames only during draw.
struct Maps {
    struct Range {
        size_t begin,end;
        int slot;
        std::array<float,4> uv;
        const hw::Instance* instance;
    };
    std::vector<Range> ranges;
    std::array<GLuint,4> textures{},samplers{};
    // Two vec4s for each distinct set of optional surface parameters.
    using Surface=std::array<float,8>;
    std::array<Surface,32> materials{};
    int used=0,materialCount=0;
    int material(const Surface& params){
        for(int i=0;i<materialCount;++i)if(materials[i]==params)return i+1;
        if(materialCount==int(materials.size()))return 0;
        materials[materialCount]=params;
        return ++materialCount;
    }
    std::array<float,4> cutoffs{};
    int slot(GLuint id,GLuint sampler,float cutoff){
        for(int i=0;i<used;++i)if(textures[i]==id && samplers[i]==sampler && cutoffs[i]==cutoff)return i+1;
        if(used==4)return 0;
        textures[used]=id;samplers[used]=sampler;cutoffs[used]=cutoff;
        return ++used;
    }
};
struct Resources {
    std::vector<size_t> order,inverse;
    std::vector<hw::Row> packed;
    std::uint64_t topology=0,geometry=0;
    unsigned consecutiveRefits=0;
    // Escape indices and leaf spans are unchanged. Reverse preorder visits
    // children before parents, even for a moving object crossing the split.
    void refit(const std::vector<rt::Triangle>& input){
        for(int j=endNode-2;j>=int(input.size()*8);j-=2){
            auto& a=packed[j];auto& b=packed[j+1];
            if(a[3]==0){
                int left=j+2,right=packed[left][3]==0?int(packed[left+1][3]):left+2;
                for(int k=0;k<3;++k){
                    a[k]=std::min(packed[left][k],packed[right][k]);
                    b[k]=std::max(packed[left+1][k],packed[right+1][k]);
                }
            }else{
                int first=int(a[3])-1;
                for(int k=0;k<3;++k){
                    float lo=INFINITY,hi=-INFINITY;
                    for(int i=first;i<first+int(b[3]);++i){
                        const auto& t=input[order[i]];
                        lo=std::min(lo,float(std::min({t.a[k],t.b[k],t.c[k]})));
                        hi=std::max(hi,float(std::max({t.a[k],t.b[k],t.c[k]})));
                    }
                    float pad=1e-6f*(1+std::max(std::abs(lo),std::abs(hi)));
                    a[k]=lo-pad;b[k]=hi+pad;
                }
            }
        }
    }
    GLuint prog=0,quad=0,data=0,staging[2]{};
    unsigned cursor=0;
    std::uint64_t revision=0;
    int rows=0,endNode=0;
    void reset(){
#ifdef TRE_VULKAN_RAYS
        hw::reset();
#endif
        if(prog)gl.DeleteProgram(prog);
        if(quad)gl.DeleteVertexArrays(1,&quad);
        if(data)releaseTextures(1,&data);
        if(staging[0])gl.DeleteBuffers(2,staging);
        *this={};
    }
};
inline Resources cache;
inline void prepare(){
#if !defined(TRE_GLES_BACKEND) && !defined(TRE_WEB_EXPERIMENT)
    if(!cache.prog)cache.prog=Pipeline::makeProgram(R"GLSL(#version 330 core
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.0-1.0,0,1);}
)GLSL",fragment);
    if(!cache.quad)gl.GenVertexArrays(1,&cache.quad);
#else
    throw std::runtime_error("TRE GPU rays require desktop OpenGL");
#endif
}
inline std::vector<std::uint8_t> render(const std::vector<rt::Triangle>& triangles,
                                        const rt::Camera& camera,const rt::Settings& s,
                                        std::shared_ptr<Canvas>* texture,std::uint64_t revision,
                                        const std::string& request,std::string& backend,std::string& device,
                                        hw::Plan* plan=nullptr,const Maps* maps=nullptr){
    validate(s,triangles.size());
#if defined(TRE_GLES_BACKEND) || defined(TRE_WEB_EXPERIMENT)
    throw std::runtime_error("TRE GPU ray tracing requires desktop OpenGL 3.3; use CPU backend on supported platforms.");
#else
    // Positions bounded well within float range; CPU supports larger scenes.
    if(camera.farDepth>1000000 || camera.halfHeight>10000)
        throw std::invalid_argument("TRE GPU ray tracing requires far depth <= 1000000 and finite projection.");
    hw::row(camera.origin);
    const void* pixels=nullptr;
    if(request!="gpu"){
#ifdef TRE_VULKAN_RAYS
        pixels=hw::dispatch(triangles,revision,camera,s,request,backend,device,plan);
#else
        if(request!="auto")throw std::runtime_error("TRE compiled without Vulkan ray query support.");
#endif
    }
    if(pixels && !texture){
        auto ptr=static_cast<const std::uint8_t*>(pixels);
        return {ptr,ptr+size_t(s.width)*s.height*4};
    }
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
    if(pixels){
        auto output=outputPool::acquire(s.width,s.height);
        glBindTexture(GL_TEXTURE_2D,output->image->id);
        auto start=hw::Clock::now();
        // Optional double-buffered pixel unpack. The current frame is always
        // presented immediately. No read from the previous frame's buffer.
        if(plan && plan->queuedTransfer){
            if(!cache.staging[0])gl.GenBuffers(2,cache.staging);
            gl.BindBuffer(GL_PIXEL_UNPACK_BUFFER,cache.staging[cache.cursor++%2]);
            gl.BufferData(GL_PIXEL_UNPACK_BUFFER,GLsizeiptr(s.width)*s.height*4,pixels,GL_STREAM_DRAW);
            if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE Vulkan transfer staging failed.");
            pixels=nullptr;
            plan->readbackMs=hw::elapsed(start);
            start=hw::Clock::now();
        }
        glTexSubImage2D(GL_TEXTURE_2D,0,0,0,s.width,s.height,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
        if(plan){plan->transferBytes=size_t(s.width)*s.height*4;plan->uploadMs=hw::elapsed(start);}
        if(glGetError()!=GL_NO_ERROR)throw std::runtime_error("TRE Vulkan texture upload failed.");
        *texture=std::move(output);
        return {};
    }
    backend="gpu";
    auto renderer=glGetString(GL_RENDERER);
    device=renderer?reinterpret_cast<const char*>(renderer):"OpenGL";
    prepare();
    auto output=outputPool::acquire(s.width,s.height);
    if(!cache.data)glGenTextures(1,&cache.data);
    glBindTexture(GL_TEXTURE_2D,cache.data);
    if(!revision || cache.revision!=revision){
        cache.revision=0;
        const bool sameTopology=plan && plan->topology==cache.topology && cache.order.size()==triangles.size();
        const bool sameGeometry=sameTopology && plan->geometry==cache.geometry;
        if(!sameTopology || (!sameGeometry && cache.consecutiveRefits>=120)){
            Tree tree(triangles);
            cache.endNode=int(tree.rows.size());
            cache.order=std::move(tree.order);
            cache.packed=std::move(tree.rows);
            cache.inverse.resize(cache.order.size());
            for(size_t i=0;i<cache.order.size();++i)cache.inverse[cache.order[i]]=i;
            cache.consecutiveRefits=0;
            if(plan)++plan->builds;
        }else{
            for(size_t i=0;i<cache.order.size();++i){
                const auto& tri=triangles[cache.order[i]];
                auto* dst=cache.packed.data()+i*8;
                if(!sameGeometry)hw::pack(tri,dst);
                else{
                    for(int k=0;k<6;++k)dst[k][3]=0;
                    const auto& mat=tri.material;
                    dst[6]=hw::row(mat.color,mat.reflectivity);
                    dst[7]={float(mat.lit),float(mat.casts),float(mat.receives),float(mat.opacity)};
                }
            }
            if(!sameGeometry){cache.refit(triangles);++cache.consecutiveRefits;++plan->refits;}
        }
        cache.topology=plan?plan->topology:0;
        cache.geometry=plan?plan->geometry:0;
        auto& rows=cache.packed;
        if(maps)for(auto& range:maps->ranges){
            for(size_t j=range.begin;j<range.end;++j){
                auto* dst=rows.data()+cache.inverse[j]*8;
                for(int k=0;k<3;++k){
                    auto idx=range.instance->indices[(j-range.instance->first)*3+k];
                    const float* v=range.instance->vertices+idx*5;
                    dst[k][3]=range.uv[0]+v[3]*range.uv[2];
                    dst[k+3][3]=range.uv[1]+(1-v[4])*range.uv[3];
                }
                dst[7][0]+=2*range.slot;
            }
        }
        int count=std::max(1,(cache.endNode+1023)/1024);
        rows.resize(count*1024);
        auto start=hw::Clock::now();
        if(count!=cache.rows){
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);
            glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
            glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA32F,1024,count,0,GL_RGBA,GL_FLOAT,rows.data());
            metrics::bytes[cache.data]=size_t(count)*1024*sizeof(hw::Row);
        }else glTexSubImage2D(GL_TEXTURE_2D,0,0,0,1024,count,GL_RGBA,GL_FLOAT,rows.data());
        if(glGetError()!=GL_NO_ERROR){cache.rows=0;throw std::runtime_error("TRE ray geometry upload failed.");}
        cache.rows=count;cache.revision=revision;
        if(plan){plan->uploadMs=hw::elapsed(start);++plan->materialUploads;}
    }
    gl.UseProgram(cache.prog);gl.BindVertexArray(cache.quad);
    auto location=[&](const char* n){return gl.GetUniformLocation(cache.prog,n);};
    auto ui=[&](const char* n,int v){gl.Uniform1i(location(n),v);};
    auto uf=[&](const char* n,double v){gl.Uniform1f(location(n),float(v));};
    auto v3=[&](const char* n,rt::Vec v){gl.Uniform3f(location(n),float(v[0]),float(v[1]),float(v[2]));};
    struct RestoreMaps {
        GLint ids[4]{},samplers[4]{};
        int n=0;
        ~RestoreMaps(){
            for(int i=0;i<n;++i){
                gl.ActiveTexture(GL_TEXTURE1+i);glBindTexture(GL_TEXTURE_2D,ids[i]);
                gl.BindSampler(1+i,samplers[i]);
            }
            gl.ActiveTexture(GL_TEXTURE0);
        }
    } saved;
    if(maps)for(int i=0;i<maps->used;++i){
        gl.ActiveTexture(GL_TEXTURE1+i);
        glGetIntegerv(GL_TEXTURE_BINDING_2D,&saved.ids[i]);
        glGetIntegerv(GL_SAMPLER_BINDING,&saved.samplers[i]);
        ++saved.n;
        glBindTexture(GL_TEXTURE_2D,maps->textures[i]);gl.BindSampler(1+i,maps->samplers[i]);
        ui(("albedo"+std::to_string(i)).c_str(),1+i);
    }
    gl.ActiveTexture(GL_TEXTURE0);
    if(maps && maps->used)gl.Uniform4fv(location("alphaCuts"),1,maps->cutoffs.data());
    if(maps && maps->materialCount)
        gl.Uniform4fv(location("surfaces[0]"),2*maps->materialCount,maps->materials[0].data());
    ui("textureOutput",texture!=nullptr);
    ui("endNode",cache.endNode);ui("triangles",0);ui("count",int(triangles.size()));ui("shadows",s.shadows);ui("bounces",s.bounces);
    gl.Uniform2f(location("imageSize"),float(s.width),float(s.height));
    v3("origin",camera.origin);v3("cameraRight",camera.right);v3("cameraUp",camera.up);v3("cameraForward",camera.forward);
    uf("halfHeight",camera.halfHeight);uf("nearDepth",camera.nearDepth);uf("farDepth",camera.farDepth);
    v3("light",rt::unit(s.light));v3("background",s.background);
    const hw::LightRows lights(s);
    gl.Uniform4fv(location("lampRows[0]"),lights.count,lights.rows.front().data());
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
