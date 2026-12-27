#pragma once
#include "RayTrace.h"
#include "RayGpu.h"

// Snapshot explicit loaded models on the graphics thread, then render on
// the CPU. No draw calls, frame submission, physics stepping or global
// lighting/effect changes. Reuse the existing image/export API for output.
namespace rayImage {
namespace rt=blue::raytrace;
inline rt::Vec rgb(Color c){
    c=checkColor(c);
    for(auto& v:c)v/=255;
    return c;
}
inline void appendModel(Model& model,const rt::Vec& eye,double reflectivity,
                        std::vector<rt::Triangle>& triangles,std::size_t& vertices,std::size_t& submittedTriangles,std::size_t triangleLimit=rt::maxTriangles){
    model.follow();
    const auto& m=model.data;
    if(!m.mesh)throw std::runtime_error("TRE raytraceImage() cannot use an unloaded model.");
    if(m.source() || m.normalOverride || m.transparent || m.opacity!=1 || m.cutoff>=0 || m.additive || m.blend ||
       m.facingMode || m.lods || m.emission!=0 || m.specular>=0 || m.shininess>=0)
        throw py::value_error("TRE raytraceImage() supports opaque untextured static meshes with diffuse colors; alpha, maps, explicit emission/specular, billboards and LOD are unsupported.");
    const auto& batches=m.material->batches;
    if(batches.empty())throw py::value_error("TRE ray tracing requires material ranges.");
    for(const auto& b:batches){
        if((!m.overrideDiffuse && b.texture) || (!m.overrideNormal && b.normalMap) || b.color[3]!=1)
            throw py::value_error("TRE raytraceImage() does not support textured or translucent material ranges.");
    }
    auto ensureCounts=[&](std::size_t numVertices,std::size_t numIndices){
        if(numIndices%3!=0 || numVertices>rt::maxVertices-vertices ||
           numIndices/3>triangleLimit-submittedTriangles)
            throw py::value_error("TRE raytraceImage() scene exceeds backend triangle or vertex limit.");
    };
    if(m.mesh->indexCount<0)throw py::value_error("TRE invalid ray tracing mesh index count.");
    ensureCounts(m.mesh->vertexCount,static_cast<std::size_t>(m.mesh->indexCount));
    // staticGeometry rejects rigged/animated meshes, but sees pending
    // deterministic static vertex edits. Restore a caller's GL read binding.
    GLint previous=0;
    glGetIntegerv(GL_COPY_READ_BUFFER_BINDING,&previous);
    blue::MeshData buffer;
    const blue::MeshData* geometry=nullptr;
    try{geometry=&staticGeometry(model,buffer);}
    catch(...){gl.BindBuffer(GL_COPY_READ_BUFFER,GLuint(previous));throw;}
    gl.BindBuffer(GL_COPY_READ_BUFFER,GLuint(previous));
    const auto& mesh=*geometry;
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
    std::vector<Vertex> world(count);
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
        material.reflectivity=reflectivity;
        material.lit=m.lit;material.casts=m.castShadow;material.receives=m.receiveShadow;
        for(std::size_t i=first/3;i<(first+length)/3;++i){
            if(assigned[i])throw py::value_error("TRE ray tracing material ranges overlap.");
            assigned[i]=true;materials[i]=material;
        }
    }
    for(std::size_t i=0;i<n;++i){
        if(!assigned[i])throw py::value_error("TRE ray tracing material ranges leave uncovered triangles.");
        const auto a=mesh.indices[3*i],b=mesh.indices[3*i+1],c=mesh.indices[3*i+2];
        if(a>=count||b>=count||c>=count)throw py::value_error("TRE ray tracing mesh index is outside vertex data.");
        triangles.push_back({world[a].pos,world[b].pos,world[c].pos,world[a].normal,world[b].normal,world[c].normal,materials[i]});
    }
}
inline unsigned threadCount=1;
struct Snapshot {
    phys::Vec origin;
    bool gpuAllowed=true;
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
inline std::shared_ptr<Snapshot> capture(py::handle input,py::handle reflection,bool gpuOnly){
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
    for(std::size_t i=0;i<count;++i)
        appendModel(*models[i],eye,reflectivities[i],triangles,vertices,submittedTriangles,gpuOnly?rayGpu::maxTriangles:rt::maxTriangles);
    return out;
}
inline py::tuple pixels(Snapshot& data,const rt::Settings& settings,bool gpu){
    auto camera=data.camera();
    std::vector<std::uint8_t> rgba;
    if(gpu)rgba=rayGpu::render(data.triangles,camera,settings,nullptr,data.revision);
    else {
        const auto count=threadCount;
        py::gil_scoped_release release;
        if(!data.acceleration){
            data.acceleration=std::make_shared<rt::Scene>(std::move(data.triangles));
            data.triangles.clear();
        }
        rgba=data.acceleration->render(camera,settings,count);
    }
    return py::make_tuple(settings.width,settings.height,py::bytes(reinterpret_cast<const char*>(rgba.data()),rgba.size()));
}
inline py::tuple render(py::handle input,int width,int height,int samples,int bounces,
                       py::handle reflection,phys::Vec lightDirection,double ambient,Color background,bool shadows,const std::string& backend){
    checkTextureThread();
    MeasureStage timer{stats.rayTracingMs};
    requireWindowView("raytraceImage()");
    rt::Settings settings;
    settings.width=width;settings.height=height;settings.samples=samples;settings.bounces=bounces;
    settings.light=lightDirection;settings.ambient=ambient;settings.background=rgb(background);settings.shadows=shadows;
    rt::validate(settings);
    if(backend!="cpu"&&backend!="gpu")throw py::value_error("TRE ray tracing backend must be cpu or gpu.");
    if(backend=="gpu" && allowCompatibility){
        auto data=capture(input,reflection,false);
#if !defined(TRE_WEB_EXPERIMENT) && !defined(TRE_GLES_BACKEND)
        try{return pixels(*data,settings,true);}
        catch(const std::invalid_argument&){}
        catch(const std::runtime_error&){}
#endif
        return pixels(*data,settings,false);
    }
    if(backend=="gpu")rayGpu::validate(settings,0);
    auto snapshot=capture(input,reflection,backend=="gpu");
    return pixels(*snapshot,settings,backend=="gpu");
}
inline rt::Settings options(int width,int height,int samples,int bounces,phys::Vec light,double ambient,Color background,bool shadows){
    rt::Settings s;
    s.width=width;s.height=height;s.samples=samples;s.bounces=bounces;
    s.light=light;s.ambient=ambient;s.background=rgb(background);s.shadows=shadows;
    rt::validate(s);
    return s;
}
inline void bind(py::module_& m){
    m.def("setRayTracingThreads",[](int n){
        if(n<0 || n>32)throw py::value_error("TRE expected 0..32 workers.");
        threadCount=n?unsigned(n):std::clamp(std::thread::hardware_concurrency(),1u,16u);
    },py::arg("count")=0);
    py::class_<Snapshot>(m,"RayScene")
        .def("render",[](Snapshot& scene,int w,int h,int samples,int bounces,phys::Vec light,double ambient,Color background,bool shadows){
            MeasureStage timer{stats.rayTracingMs};
            return pixels(scene,options(w,h,samples,bounces,light,ambient,background,shadows),false);
        },py::arg("width"),py::arg("height"),py::kw_only(),py::arg("samples")=1,py::arg("bounces")=1,
           py::arg("lightDirection")=phys::Vec{.4,1,.3},py::arg("ambient")=.2,py::arg("background")=Color{0,0,0},py::arg("shadows")=true)
        .def("renderTexture",[](Snapshot& scene,int w,int h,int bounces,phys::Vec light,double ambient,Color background,bool shadows){
            MeasureStage timer{stats.rayTracingMs};
            if(!scene.gpuAllowed)throw py::value_error("TRE GPU ray scenes support at most 128 triangles.");
            auto settings=options(w,h,1,bounces,light,ambient,background,shadows);
            auto camera=scene.camera();
            std::shared_ptr<Canvas> result;
            rayGpu::render(scene.triangles,camera,settings,&result,scene.revision);
            return result;
        },py::arg("width"),py::arg("height"),py::kw_only(),py::arg("bounces")=1,
           py::arg("lightDirection")=phys::Vec{.4,1,.3},py::arg("ambient")=.2,py::arg("background")=Color{0,0,0},py::arg("shadows")=true);
    m.def("createRayScene",[](py::handle models,py::handle reflect){
        MeasureStage timer{stats.rayTracingMs};
        auto scene=capture(models,reflect,false);
        // Store a CPU acceleration structure once. Retain the tiny triangle
        // array for the GPU backend only for scenes within its limit.
        {
            py::gil_scoped_release release;
            if(scene->triangles.size()<=rayGpu::maxTriangles)
                scene->acceleration=std::make_shared<rt::Scene>(scene->triangles);
            else{
                scene->acceleration=std::make_shared<rt::Scene>(std::move(scene->triangles));
                scene->gpuAllowed=false;
            }
        }
        return scene;
    },py::arg("models"),py::arg("reflectivities").none()=py::none());
    m.def("raytraceImage",&render,py::arg("models"),py::arg("width"),py::arg("height"),py::kw_only(),
          py::arg("samples")=1,py::arg("bounces")=1,py::arg("reflectivities").none()=py::none(),
          py::arg("lightDirection")=phys::Vec{.4,1,.3},py::arg("ambient")=.2,
          py::arg("background")=Color{0,0,0},py::arg("shadows")=true,py::arg("backend")="cpu",
          "Trace explicit opaque static triangle meshes from the current camera. CPU default or experimental bounded desktop GLSL GPU backend; returns top-down RGBA bytes, no realtime promise.");
}
} // namespace rayImage
