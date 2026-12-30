#pragma once
#include "RayTrace.h"
#include "RayGpu.h"

// Snapshot loaded models on the graphics thread. Only renderTexture with
// present=true draws to the active view. The caller still owns flip().
namespace rayImage {
namespace rt=blue::raytrace;
inline rt::Vec rgb(Color c){
    c=checkColor(c);
    for(auto& v:c)v/=255;
    return c;
}
inline const blue::MeshData& sourceGeometry(Mesh& mesh){
    if(!mesh.raySource || mesh.rayRevision!=mesh.revision){
        struct ReadBinding {
            GLint old=0;
            ReadBinding(){glGetIntegerv(GL_COPY_READ_BUFFER_BINDING,&old);}
            ~ReadBinding(){gl.BindBuffer(GL_COPY_READ_BUFFER,GLuint(old));}
        } guard;
        mesh.raySource=std::make_shared<blue::MeshData>(readGeometry(mesh));
        mesh.rayRevision=mesh.revision;
    }
    return *mesh.raySource;
}
// Transform the ray once. The parameter remains a world-space distance
// under nonuniform scale. Keep the pose and topology in the native buffers.
inline std::optional<double> pickMesh(Model& model,rt::Vec eye,rt::Vec dir,double lo,double hi){
    checkTextureThread();
    model.refresh();
    auto& m=model.data;
    if(!m.mesh || !rt::finite(eye) || !rt::finite(dir) || hi<lo)return {};
    const auto basis=m.axes();
    const auto offset=rt::sub(eye,m.pos);
    for(int k=0;k<3;++k){
        if(!m.scale[k])return {};
        eye[k]=rt::dot(offset,basis[k])/m.scale[k];
    }
    auto world=dir;
    for(int k=0;k<3;++k)dir[k]=rt::dot(world,basis[k])/m.scale[k];
    const auto& topology=model.player?model.player->source():sourceGeometry(*m.mesh);
    const auto& points=model.player?model.player->result().vertices:topology.vertices;
    const auto& indices=topology.indices;
    auto vertex=[&](size_t k){
        auto j=size_t(indices[k])*blue::MeshData::stride;
        if(j+2>=points.size())throw py::value_error("TRE invalid pick mesh");
        return rt::Vec{points[j],points[j+1],points[j+2]};
    };
    bool found=false;
    for(size_t i=0;i+2<indices.size();i+=3){
        auto a=vertex(i),ab=rt::sub(vertex(i+1),a),ac=rt::sub(vertex(i+2),a);
        auto p=rt::cross(dir,ac);
        double det=rt::dot(ab,p);
        if(det==0)continue;
        auto s=rt::sub(eye,a);
        double u=rt::dot(s,p)/det;
        if(u<0 || u>1)continue;
        auto q=rt::cross(s,ab);
        double v=rt::dot(dir,q)/det;
        if(v<0 || u+v>1)continue;
        double t=rt::dot(ac,q)/det;
        if(t>=lo && t<=hi){hi=t;found=true;}
    }
    return found?std::optional<double>{hi}:std::nullopt;
}
inline void appendModel(const Model_set& m,const rt::Vec& eye,double reflectivity,
                        std::vector<rt::Triangle>& triangles,std::size_t& vertices,
                        std::size_t& submittedTriangles,Model* original=nullptr,bool materialOnly=false){
    const auto firstTriangle=submittedTriangles;
    if(!m.mesh)throw std::runtime_error("TRE raytraceImage() cannot use an unloaded model.");
    if((original && m.source()) || m.normalOverride || !(m.opacity>=0 && m.opacity<=1) || m.cutoff>=0 || m.additive || (m.blend && (original || m.opacity>=1)) ||
       m.facingMode || m.lods || m.emission!=0 || m.specular>=0 || m.shininess>=0)
        throw py::value_error("TRE raytraceImage() supports untextured meshes with diffuse colors and opacity; cutouts, maps, explicit emission/specular, billboards and LOD are unsupported.");
    const auto& batches=m.material->batches;
    if(batches.empty())throw py::value_error("TRE ray tracing requires material ranges.");
    for(const auto& b:batches){
        if((!m.overrideDiffuse && b.texture) || (!m.overrideNormal && b.normalMap) || !(b.color[3]>=0 && b.color[3]<=1))
            throw py::value_error("TRE raytraceImage() does not support textured or invalid material ranges.");
    }
    auto ensureCounts=[&](std::size_t numVertices,std::size_t numIndices){
        if(numIndices%3!=0 || numVertices>rt::maxVertices-vertices ||
           numIndices/3>rt::maxTriangles-submittedTriangles)
            throw py::value_error("TRE raytraceImage() scene exceeds backend triangle or vertex limit.");
    };
    if(m.mesh->indexCount<0)throw py::value_error("TRE invalid ray tracing mesh index count.");
    ensureCounts(m.mesh->vertexCount,static_cast<std::size_t>(m.mesh->indexCount));
    // Explicit snapshots must also see edits not yet uploaded to the mesh.
    blue::MeshData posed;
    if(original && original->player){
        posed=original->player->result();
        posed.indices=original->player->source().indices;
    }
    const auto& mesh=original && original->player?posed:sourceGeometry(*m.mesh);
    if(mesh.vertices.size()%blue::MeshData::stride)
        throw py::value_error("TRE ray tracing mesh has incomplete vertices.");
    const auto count=mesh.vertices.size()/blue::MeshData::stride;
    ensureCounts(count,mesh.indices.size());
    vertices+=count;submittedTriangles+=mesh.indices.size()/3;
    if(!mesh.normals.empty() && mesh.normals.size()!=count)
        throw py::value_error("TRE ray tracing mesh has invalid normals.");

    const auto axes=m.axes();
    const auto translation=rt::sub(m.pos,eye);
    struct Vertex {rt::Vec pos,normal;};
    std::vector<Vertex> world(materialOnly?0:count);
    if(!materialOnly)
    for(std::size_t i=0;i<count;++i){
        auto& out=world[i];
        out.pos=translation;
        out.normal={};
        const auto offset=i*blue::MeshData::stride;
        for(int k=0;k<3;++k){
            out.pos=rt::add(out.pos,rt::mul(axes[k],double(mesh.vertices[offset+k])*m.scale[k]));
            if(!mesh.normals.empty())
                out.normal=rt::add(out.normal,rt::mul(axes[k],double(mesh.normals[i][k])/m.scale[k]));
        }
        if(!rt::finite(out.pos)||!rt::finite(out.normal))
            throw py::value_error("TRE ray tracing transformed vertex is not finite.");
        out.normal=rt::normalOr(out.normal,{});
    }
    const std::size_t n=mesh.indices.size()/3;
    std::vector<rt::Material> materials(n);
    std::vector<bool> assigned(n,false);
    for(const auto& b:batches){
        // As in raster rendering, a single range covers replacement
        // topology. Multiple ranges must exactly cover their own triangles.
        const std::size_t first=b.first;
        const std::size_t length=batches.size()==1?mesh.indices.size():b.count;
        if(first%3 || length%3 || first>mesh.indices.size() || length>mesh.indices.size()-first)
            throw py::value_error("TRE ray tracing material range is outside mesh geometry.");
        rt::Material material;
        material.color=rgb(m.color);
        for(int k=0;k<3;++k){
            if(!std::isfinite(b.color[k])||b.color[k]<0||b.color[k]>1)
                throw py::value_error("TRE ray tracing material diffuse color is outside [0,1].");
            material.color[k]*=b.color[k];
        }
        material.reflectivity=reflectivity;material.opacity=m.opacity*b.color[3];
        material.lit=m.lit;material.casts=m.castShadow;material.receives=m.receiveShadow;
        for(std::size_t i=first/3;i<(first+length)/3;++i){
            if(assigned[i])throw py::value_error("TRE ray tracing material ranges overlap.");
            assigned[i]=true;materials[i]=material;
        }
    }
    if(triangles.size()<firstTriangle+n)triangles.resize(firstTriangle+n);
    for(std::size_t i=0;i<n;++i){
        if(!assigned[i])throw py::value_error("TRE ray tracing material ranges leave uncovered triangles.");
        if(materialOnly){triangles[firstTriangle+i].material=materials[i];continue;}
        const auto a=mesh.indices[3*i],b=mesh.indices[3*i+1],c=mesh.indices[3*i+2];
        if(a>=count||b>=count||c>=count)throw py::value_error("TRE ray tracing mesh index is outside vertex data.");
        triangles[firstTriangle+i]={world[a].pos,world[b].pos,world[c].pos,world[a].normal,world[b].normal,world[c].normal,materials[i]};
    }
}
inline unsigned threadCount=1;
struct Snapshot {
    phys::Vec origin;
    std::string backend,device;
    std::vector<rt::Triangle> triangles;
    std::shared_ptr<const rt::Scene> acceleration;
    std::uint64_t revision=++nextRevision;
    std::uint64_t epoch=metrics::epoch;
    rt::Camera camera()const{
        checkTextureThread();
        requireWindowView("RayScene");
        if(epoch!=metrics::epoch)throw std::runtime_error("TRE scene expired after quit().");
        g_camera.follow();
        rt::Camera camera;
        camera.origin=rt::sub(g_camera.pos,origin);
        camera.origin[0]+=cameraShake[0];camera.origin[1]+=cameraShake[1];
        const auto basis=Camera::basis({g_camera.yaw,g_camera.pitch,g_camera.roll});
        camera.right=basis[0];camera.up=basis[1];camera.forward=rt::mul(basis[2],-1);
        camera.halfHeight=std::tan(g_camera.fov*pi_val/360.)/g_camera.zoom;
        camera.nearDepth=Camera::nearPlane;camera.farDepth=g_camera.renderDepth;
        rt::validate(camera);
        return camera;
    }
};
inline std::shared_ptr<Snapshot> capture(py::handle input,py::handle reflection){
    checkTextureThread();
    auto sequence=[](py::handle value,const char* error){
        if(!py::isinstance<py::sequence>(value) || py::isinstance<py::str>(value) || py::isinstance<py::bytes>(value))
            throw py::type_error(error);
        return py::borrow<py::sequence>(value);
    };
    auto objects=sequence(input,"TRE raytraceImage() expects a finite sequence of Model objects.");
    const auto count=py::len(objects);
    if(count>rt::maxModels)throw py::value_error("TRE raytraceImage() supports up to 512 models.");
    std::vector<std::shared_ptr<Model>> models;
    models.reserve(count);
    std::vector<double> reflectivities(count,0);
    if(!reflection.is_none()){
        auto values=sequence(reflection,"TRE raytraceImage() reflectivities must be a sequence of numbers.");
        if(py::len(values)!=count)throw py::value_error("TRE raytraceImage() requires one reflectivity per model.");
        for(std::size_t i=0;i<count;++i){
            auto v=argument<double>(values[i],"raytraceImage().reflectivities","a number from 0 to 1");
            if(!(v>=0 && v<=1 && std::isfinite(v)))throw py::value_error("TRE ray tracing reflectivity must be from 0 to 1.");
            reflectivities[i]=v;
        }
    }
    for(std::size_t i=0;i<count;++i){
        auto model=argument<std::shared_ptr<Model>>(objects[i],"raytraceImage().models","a Model");
        if(!model)throw py::type_error("TRE raytraceImage() cannot render None.");
        models.push_back(std::move(model));
    }
    // Converting custom Python sequences above may run callbacks. Re-check
    // the context before retaining native scene state.
    checkTextureThread();
    requireWindowView("raytraceImage()");
    g_camera.follow();
    auto eye=g_camera.pos;
    eye[0]+=cameraShake[0];eye[1]+=cameraShake[1];
    finiteValues(eye,"raytraceImage().camera");
    auto out=std::make_shared<Snapshot>();
    out->origin=eye;
    auto& triangles=out->triangles;
    std::size_t vertices=0,submittedTriangles=0;
    for(std::size_t i=0;i<count;++i){
        auto& model=*models[i];
        model.follow();
        auto mirror=reflection.is_none() && model.data.reflectivity>=0?model.data.reflectivity:reflectivities[i];
        appendModel(model.data,eye,mirror,triangles,vertices,submittedTriangles,&model);
    }
    return out;
}
inline void checkBackend(const std::string& backend){
    if(backend!="cpu" && backend!="gpu" && backend!="auto" && backend!="vulkan" && backend!="rtx")
        throw py::value_error("TRE ray backend must be cpu, gpu, auto, vulkan or rtx.");
}
using Direction=std::optional<phys::Vec>;
using Ambient=std::optional<double>;
using Shadows=std::optional<bool>;

inline rt::Settings options(int width,int height,int samples,int bounces,Direction light,Ambient ambient,
                            Color background,Shadows shadows,bool gpu){
    rt::Settings s;
    s.width=width;s.height=height;s.samples=samples;s.bounces=bounces;
    s.background=rgb(background);
    if(light){
        // A per-call direction deliberately retains the old neutral sun.
        s.light=*light;
        s.neutral(ambient.value_or(.2));
        s.shadows=shadows.value_or(true);
    }else{
        const auto& cfg=lighting;
        s.enabled=cfg.enabled;
        s.shadows=shadows.value_or(cfg.shadows);
        s.strength=cfg.strength;
        s.exposure=cfg.exposure;s.specular=cfg.specular;s.gloss=cfg.shininess;
        s.gamma=2.2;
        if(ambient && !(*ambient>=0 && *ambient<=1))throw py::value_error("TRE ray ambient must be in [0,1].");
        for(int i=0;i<3;++i){
            s.light[i]=cfg.direction[i];
            s.sun[i]=cfg.sun[i]*cfg.intensity/255;
            s.sky[i]=ambient.value_or(cfg.sky[i]*cfg.ambient/255);
            s.ground[i]=ambient.value_or(cfg.ground[i]*cfg.ambient/255);
        }
    }
    rt::validate(s,gpu);
    return s;
}

// The BVH is static. Resolve emitters after camera attachments have been
// updated, before releasing the GIL or submitting work to either GPU path.
inline void gatherLamps(rt::Settings& s,bool present=false){
    if(!s.enabled || lightSources.empty() || !lightLimit){stats.objectLights=0;return;}
    const auto c=shakenCamera();
    const auto projection=cameraProjection(c,present?double(w_x)/w_y:double(s.width)/s.height);
    LocalLights lamps;
    lamps.collect(c,projection,viewProjection(c,projection),false);
    s.lamps=lamps;
}
inline py::tuple pixels(Snapshot& data,rt::Settings settings,const std::string& backend){
    auto camera=data.camera();
    gatherLamps(settings);
    std::vector<std::uint8_t> rgba;
    checkBackend(backend);
    if(backend!="cpu")rgba=rayGpu::render(data.triangles,camera,settings,nullptr,data.revision,backend,data.backend,data.device);
    else {
        data.backend="cpu";data.device="CPU";
        const auto count=threadCount;
        py::gil_scoped_release release;
        if(!data.acceleration){
            data.acceleration=std::make_shared<rt::Scene>(data.triangles);
        }
        rgba=data.acceleration->render(camera,settings,count);
    }
    return py::make_tuple(settings.width,settings.height,py::bytes(reinterpret_cast<const char*>(rgba.data()),rgba.size()));
}
inline py::tuple render(py::handle input,int width,int height,int samples,int bounces,
                       py::handle reflection,Direction lightDirection,Ambient ambient,Color background,Shadows shadows,const std::string& backend){
    checkTextureThread();
    MeasureStage timer{stats.rayTracingMs};
    requireWindowView("raytraceImage()");
    checkBackend(backend);
    auto snapshot=capture(input,reflection);
    auto settings=options(width,height,samples,bounces,lightDirection,ambient,background,shadows,backend!="cpu");
    if(backend=="gpu" && allowCompatibility){
#if !defined(TRE_WEB_EXPERIMENT) && !defined(TRE_GLES_BACKEND)
        try{return pixels(*snapshot,settings,backend);}
        catch(const std::invalid_argument&){}
        catch(const std::runtime_error&){}
#endif
        rt::validate(settings); // CPU fallback keeps its own work budget.
        return pixels(*snapshot,settings,"cpu");
    }
    return pixels(*snapshot,settings,backend);
}
inline std::pair<int,int> dimensions(std::optional<int> width,std::optional<int> height){
    // w_x/w_y are drawable pixels or the active render target size.
    // Resolve on every frame, including after changing windows.
    int w=width.value_or(w_x),h=height.value_or(w_y);
    if((width && (w<1 || w>rt::maxGpuSide)) || (height && (h<1 || h>rt::maxGpuSide)))
        throw py::value_error("TRE renderTexture dimensions must be in 1..8192.");
    if(width && !height)h=std::max(1,int(std::round(double(w)*w_y/w_x)));
    if(height && !width)w=std::max(1,int(std::round(double(h)*w_x/w_y)));
    return {w,h};
}
inline void bind(py::module_& m){
    m.def("setRayTracingThreads",[](int n){
        if(n<0 || n>32)throw py::value_error("TRE expected 0..32 workers.");
        threadCount=n?unsigned(n):std::clamp(std::thread::hardware_concurrency(),1u,16u);
    },py::arg("count")=0);
    py::class_<Snapshot>(m,"RayScene")
        .def_ro("backend",&Snapshot::backend)
        .def_ro("device",&Snapshot::device)
        .def("render",[](Snapshot& scene,int w,int h,int samples,int bounces,Direction light,Ambient ambient,Color background,Shadows shadows,const std::string& backend){
            MeasureStage timer{stats.rayTracingMs};
            return pixels(scene,options(w,h,samples,bounces,light,ambient,background,shadows,backend!="cpu"),backend);
        },py::arg("width"),py::arg("height"),py::kw_only(),py::arg("samples")=1,py::arg("bounces")=1,
           py::arg("lightDirection").none()=py::none(),py::arg("ambient").none()=py::none(),py::arg("background")=Color{0,0,0},py::arg("shadows").none()=py::none(),py::arg("backend")="cpu")
        .def("renderTexture",[](Snapshot& scene,std::optional<int> width,std::optional<int> height,int bounces,
                               Direction light,Ambient ambient,Color background,Shadows shadows,const std::string& backend,bool present){
            MeasureStage timer{stats.rayTracingMs};
            checkBackend(backend);
            if(backend=="cpu")throw py::value_error("TRE renderTexture needs a GPU backend. Use render() for CPU pixels.");
            auto camera=scene.camera();
            auto [w,h]=dimensions(width,height);
            auto settings=options(w,h,1,bounces,light,ambient,background,shadows,true);
            gatherLamps(settings,present);
            // Both shaders apply the texture aspect. Compensate for non-square
            // samples when this texture is destined for a differently shaped view.
            if(present)camera.right=rt::mul(camera.right,(double(w_x)*h)/(double(w_y)*w));
            std::shared_ptr<Canvas> result;
            rayGpu::render(scene.triangles,camera,settings,&result,scene.revision,backend,scene.backend,scene.device);
            if(present){
                Hud_set quad;
                quad.texture=result->image->id;
                quad.size={double(w_x),double(w_y)};
                quad.transparent=false;
                quad.smooth=true;
                drawHud(quad);
                flushHud(); // Complete batched reads before the pool can reuse this texture.
            }
            return result;
        },py::arg("width").none()=py::none(),py::arg("height").none()=py::none(),py::kw_only(),py::arg("bounces")=1,
           py::arg("lightDirection").none()=py::none(),py::arg("ambient").none()=py::none(),py::arg("background")=Color{0,0,0},
           py::arg("shadows").none()=py::none(),py::arg("backend")="auto",py::arg("present")=false,
           "Trace at the current resolution or a custom size. Set present=True to fill the active view before flip().");
    m.def("createRayScene",[](py::handle models,py::handle reflect){
        MeasureStage timer{stats.rayTracingMs};
        // Retain immutable geometry. Build each backend lazily on first use.
        return capture(models,reflect);
    },py::arg("models"),py::arg("reflectivities").none()=py::none());
    m.def("raytraceImage",&render,py::arg("models"),py::arg("width"),py::arg("height"),py::kw_only(),
          py::arg("samples")=1,py::arg("bounces")=1,py::arg("reflectivities").none()=py::none(),
          py::arg("lightDirection").none()=py::none(),py::arg("ambient").none()=py::none(),
          py::arg("background")=Color{0,0,0},py::arg("shadows").none()=py::none(),py::arg("backend")="cpu",
          "Trace untextured models at their current pose including alpha surfaces. Returns top-down RGBA bytes. For live camera updates reuse a RayScene.");
}
} // namespace rayImage

#include "RayGlobal.h"
