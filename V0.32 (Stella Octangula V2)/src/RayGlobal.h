#pragma once
// Consume the normal 3D submission queue before HUD composition. Retain only
// numeric scene keys, never Models or their Python owners.
namespace rayImage {
struct Config {
    std::optional<int> width,height;
    int bounces=1;
    double mirror=.2;
    std::string backend="auto",mode="strict",transfer="direct";
};
struct ObjectKey {
    std::uint64_t mesh,material;
    phys::Transform pose;
    Color color;
    double mirror;
    float opacity;
    bool lit,casts,receives;
    std::uint64_t texture=0;
    std::array<float,4> uv{};
    GLuint sampler=0;
    float cutoff=-1;
    rayGpu::Maps::Surface surface{};
    std::uint64_t normalTexture=0,ormTexture=0,mapping=0;
    bool operator==(const ObjectKey& o) const {
        return surface==o.surface && normalTexture==o.normalTexture && ormTexture==o.ormTexture &&
            mapping==o.mapping && cutoff==o.cutoff && texture==o.texture && uv==o.uv && sampler==o.sampler && mesh==o.mesh && material==o.material && pose.pos==o.pose.pos &&
            pose.rot==o.pose.rot && pose.scale==o.pose.scale && color==o.color &&
            mirror==o.mirror && opacity==o.opacity && lit==o.lit &&
            casts==o.casts && receives==o.receives;
    }
};
struct Global {
    Config cfg;
    blue::hardware::Plan plan;
    rayGpu::Maps maps;
    int fallbackIndex=-1;
    std::uint64_t materialChanges=0;
    std::vector<ObjectKey> objects;
    std::vector<rt::Triangle> triangles;
    rt::Vec anchor{};
    std::uint64_t revision=0,updates=0,dispatches=0,hits=0;
    rt::Camera camera;
    rt::Settings settings;
    std::shared_ptr<Canvas> image;
    std::string backend,device,fallback;
    bool matches(const rt::Camera& c,const rt::Settings& s) const {
        const auto& a=camera;
        const auto& b=settings;
        if(!image || a.origin!=c.origin || a.right!=c.right || a.up!=c.up ||
           a.forward!=c.forward || a.halfHeight!=c.halfHeight ||
           a.nearDepth!=c.nearDepth || a.farDepth!=c.farDepth ||
           b.width!=s.width || b.height!=s.height || b.bounces!=s.bounces ||
           b.light!=s.light || b.background!=s.background || b.shadows!=s.shadows ||
           b.enabled!=s.enabled || b.sun!=s.sun || b.sky!=s.sky || b.ground!=s.ground ||
           b.exposure!=s.exposure || b.specular!=s.specular || b.gloss!=s.gloss ||
           b.strength!=s.strength || b.gamma!=s.gamma || b.lamps.count!=s.lamps.count)return false;
        for(int i=0;i<s.lamps.count;++i){
            if(b.lamps.positions[i]!=s.lamps.positions[i] || b.lamps.powers[i]!=s.lamps.powers[i] ||
               b.lamps.axes[i]!=s.lamps.axes[i])return false;
        }
        return true;
    }
};
inline Global current;
inline void resetGlobal(){globalEnabled=false;current=Global{};}

template<class Entry> rayGpu::Maps::Surface raySurface(const Entry& q){
    const auto& m=q.model;
    return {m.surface[0],m.surface[1],m.surface[2],m.emission,m.specular,m.shininess,0,0};
}
// Bits are carried as small, exactly representable integers in the old
// lighting flag. Preserve the eight-texel triangle stride on both backends.
template<class Entry,class Batch> int raySlots(const Entry& q,const Batch& b){
    auto& maps=current.maps;
    const auto& m=q.model;
    GLuint diffuse=q.image?q.image->id:(m.overrideDiffuse?0:b.texture);
    GLuint normal=q.normalImage?q.normalImage->id:(m.overrideNormal?0:b.normalMap);
    GLuint orm=q.ormImage?q.ormImage->id:0;
    if(m.cutoff>=0 && !diffuse)return -1;
    if(diffuse && m.transparent && m.cutoff<0 && m.opacity>=1)return -1;
    int a=diffuse?maps.slot(diffuse,q.sampler,m.cutoff):0;
    int n=normal?maps.slot(normal,q.sampler,-1):0;
    int o=orm?maps.slot(orm,q.sampler,-1):0;
    bool extra=m.surface[0]>=0 || m.emission!=0 || m.specular>=0 || m.shininess>=0;
    int material=extra?maps.material(raySurface(q)):0;
    if((diffuse && !a)||(normal && !n)||(orm && !o)||(extra && !material))return -2;
    return a+5*(n+5*(o+5*material));
}
inline const char* unsupported(){
    auto& g=current;
    g.fallbackIndex=-1;
    g.maps.used=g.maps.materialCount=0;g.maps.ranges.clear();
    if(g_wireframe)return "wireframe";
    if(scene.size()>rt::maxModels)return "model limit";
    std::size_t vertices=0,triangles=0;
    for(const auto& q:scene){
        const auto& m=q.model;
        ++g.fallbackIndex;
        if(q.stream || m.skin)return "instance stream or skin";
        if(m.distanceLimit<0)return "shadow-only distance range";
        if(m.additive || (m.blend && m.opacity>=1) || m.facingMode || m.lods)return "raster material or LOD";
        for(const auto& b:m.material->batches){
            int slots=raySlots(q,b);
            if(slots==-1)return "unsupported diffuse alpha mode";
            if(slots==-2)return "texture or surface limit";
            if(slots && g.cfg.mode!="hybrid")return "material needs hybrid mode";
            if(slots && g.cfg.backend!="gpu" && g.cfg.backend!="auto")return "hybrid material requires OpenGL";
        }
        vertices+=m.mesh->vertexCount;
        triangles+=m.mesh->indexCount/3;
        if(vertices>rt::maxVertices || triangles>rt::maxTriangles)return "geometry limit";
    }
    g.fallbackIndex=-1;
    return nullptr;
}

inline void syncGeometry(const phys::Vec& eye){
    auto& g=current;
    bool rebase=!g.revision;
    for(int i=0;i<3;++i)rebase|=std::abs(eye[i]-g.anchor[i])>4096;
    if(rebase)g.anchor=eye;
    bool dirty=rebase || g.objects.size()!=scene.size();
    std::size_t vertices=0,faces=0;
    bool geometry=dirty,topology=dirty;
    g.objects.resize(scene.size());
    g.plan.instances.resize(scene.size());
    g.maps.ranges.clear();
    // A topology change shifts following spans. A transform or tint edit
    // only replaces the affected model's existing range.
    bool shifted=rebase;
    for(std::size_t i=0;i<scene.size();++i){
        const auto& q=scene[i];
        const auto& m=q.model;
        auto color=m.color;
        for(int k=0;k<3;++k)color[k]=std::clamp(color[k]*q.shade[k],0.,255.);
        ObjectKey key{m.mesh->revision,m.material->revision,m,color,
                      m.reflectivity<0?g.cfg.mirror:m.reflectivity,m.opacity,m.lit,m.castShadow,m.receiveShadow};
        auto& old=g.objects[i];
        key.texture=q.image?q.image->revision:0;
        key.surface=raySurface(q);
        key.mapping=m.mapRevision;
        key.normalTexture=q.normalImage?q.normalImage->revision:0;
        key.ormTexture=q.ormImage?q.ormImage->revision:0;
        key.cutoff=m.cutoff;key.uv=m.uv;key.sampler=q.sampler;
        shifted|=key.mesh!=old.mesh;
        topology|=shifted;
        bool moved=shifted || key.pose.pos!=old.pose.pos || key.pose.rot!=old.pose.rot || key.pose.scale!=old.pose.scale;
        geometry|=moved;
        const auto first=faces;
        auto& instance=g.plan.instances[i];
        if(shifted || !(key==g.objects[i])){
            dirty=true;
            auto copy=m;
            copy.color=color;
            // Map and BRDF attributes are evaluated per hit in the GL shader.
            copy.overrideDiffuse=copy.overrideNormal=true;
            copy.normalOverride.reset();
            copy.cutoff=copy.specular=copy.shininess=-1;
            copy.emission=0;
            appendModel(copy,g.anchor,key.mirror,g.triangles,vertices,faces,nullptr,!moved);
            if(moved)++g.updates;else ++g.materialChanges;
            g.objects[i]=key;
        }else{
            vertices+=m.mesh->vertexCount;
            faces+=m.mesh->indexCount/3;
        }
        const auto& mesh=sourceGeometry(*m.mesh);
        instance.mesh=key.mesh;instance.first=first;instance.count=faces-first;
        instance.vertices=mesh.vertices.data();instance.indices=mesh.indices.data();
        if(moved){
            auto axes=m.axes();
            for(int a=0;a<3;++a){
                for(int j=0;j<3;++j)instance.transform[a][j]=float(axes[j][a]*m.scale[j]);
                instance.transform[a][3]=float(m.pos[a]-g.anchor[a]);
            }
        }
        for(const auto& b:m.material->batches){
            int slots=raySlots(q,b);
            if(!slots)continue;
            auto begin=first+b.first/3;
            auto end=m.material->batches.size()==1?faces:begin+b.count/3;
            g.maps.ranges.push_back({begin,end,slots,m.uv,&instance});
        }
    }
    if(dirty){
        if(topology)g.plan.topology=++nextRevision;
        if(geometry)g.plan.geometry=++nextRevision;
        g.triangles.resize(faces);
        g.revision=++nextRevision;
        g.image.reset();
    }
}

inline bool drawGlobal(){
    auto& g=current;
    g.plan.waitMs=g.plan.readbackMs=g.plan.uploadMs=0;
    g.plan.queuedTransfer=g.cfg.transfer=="pbo";
    g.plan.transferBytes=0;
    if(const char* reason=unsupported()){
        // Preserve depth, animated meshes and transparency together in a
        // mixed batch. Never silently discard the incompatible objects.
        g.fallback=reason;
        return false;
    }
    g.fallback.clear();
    MeasureStage timer{stats.rayTracingMs};
    auto [w,h]=dimensions(g.cfg.width,g.cfg.height);
    auto s=options(w,h,1,g.cfg.bounces,{},{},g_windowColor,{},true);
    if(s.enabled)s.lamps=view.lights;
    const auto& c=view.camera;
    try{syncGeometry(c.pos);}
    catch(...){g.objects.clear();g.revision=0;g.image.reset();throw;}
    rt::Camera camera;
    camera.origin=rt::sub(c.pos,g.anchor);
    const auto basis=Camera::basis({c.yaw,c.pitch,c.roll});
    camera.right=basis[0];camera.up=basis[1];camera.forward=rt::mul(basis[2],-1);
    camera.halfHeight=std::tan(c.fov*pi_val/360.)/c.zoom;
    camera.nearDepth=Camera::nearPlane;camera.farDepth=c.renderDepth;
    rt::validate(camera);
    camera.right=rt::mul(camera.right,(double(w_x)*h)/(double(w_y)*w));
    if(g.matches(camera,s)){
        ++g.hits;
    }else{
        g.image.reset();
        rayGpu::render(g.triangles,camera,s,&g.image,g.revision,(g.maps.used || g.maps.materialCount)?"gpu":g.cfg.backend,g.backend,g.device,&g.plan,&g.maps);
        g.camera=camera;
        g.settings=s;
        ++g.dispatches;
    }
    // This is scene color, before camera processing and ordinary HUD. Do
    // not recurse into flushScene(), even when HUD batching is enabled.
    Hud_set quad;
    quad.texture=g.image->image->id;
    quad.size={double(w_x),double(w_y)};
    quad.transparent=false;
    quad.smooth=true;
    drawHud(quad,false,true);
    flushHud();
    return true;
}
inline void bindGlobal(py::module_& m){
    m.def("setRayTracing",[](bool enabled,const std::string& backend,std::optional<int> width,
                            std::optional<int> height,int bounces,double reflectivity,const std::string& mode,const std::string& transfer){
        checkTextureThread();
        requireWindowView("setRayTracing()");
        checkBackend(backend);
        if(transfer!="direct" && transfer!="pbo")throw py::value_error("TRE transfer must be direct or pbo.");
        if(mode!="strict" && mode!="hybrid")throw py::value_error("TRE ray mode must be strict or hybrid.");
        if(backend=="cpu")throw py::value_error("TRE global ray tracing requires a GPU backend.");
        if(bounces<0 || bounces>2 || !(reflectivity>=0 && reflectivity<=1))
            throw py::value_error("TRE expected 0..2 bounces and reflectivity in [0,1].");
        if(enabled){
#if defined(TRE_GLES_BACKEND) || defined(TRE_WEB_EXPERIMENT)
            throw std::runtime_error("TRE global ray tracing requires desktop OpenGL.");
#endif
            auto [w,h]=dimensions(width,height);
            rt::Settings s;s.width=w;s.height=h;
            rt::validate(s,true);
        }
        auto& cfg=current.cfg;
        if(enabled==globalEnabled && (!enabled || (cfg.width==width && cfg.height==height &&
           cfg.bounces==bounces && cfg.mirror==reflectivity && cfg.backend==backend && cfg.mode==mode && cfg.transfer==transfer)))return;
        if(!scene.empty())throw py::value_error("Set ray tracing before drawing the 3D scene.");
        if(!enabled){resetGlobal();return;}
        if(cfg.backend!=backend || cfg.mode!=mode || cfg.transfer!=transfer){
            current.image.reset();
            current.backend.clear();
            current.device.clear();
        }
        cfg={width,height,bounces,reflectivity,backend,mode,transfer};
        globalEnabled=true;
    },py::arg("enabled")=true,py::kw_only(),py::arg("backend")="auto",
       py::arg("width").none()=py::none(),py::arg("height").none()=py::none(),
       py::arg("bounces")=1,py::arg("reflectivity")=.2,py::arg("mode")="strict",py::arg("transfer")="direct");
    m.def("rayTracingInfo",[](){
        const auto& g=current;
        py::dict info;
        info["enabled"]=globalEnabled;
        info["backend"]=g.fallback.empty()?g.backend:std::string("raster");
        info["device"]=g.device;
        info["fallback"]=g.fallback;
        info["width"]=g.image && g.fallback.empty()?g.settings.width:0;
        info["height"]=g.image && g.fallback.empty()?g.settings.height:0;
        info["textureSlots"]=g.maps.used;
        info["surfaceSlots"]=g.maps.materialCount;
        info["mode"]=g.cfg.mode;
        info["fallbackIndex"]=g.fallbackIndex;
        info["materialUpdates"]=g.materialChanges;
        info["geometryBuilds"]=g.plan.builds;
        info["meshBuilds"]=g.plan.meshBuilds;
        info["refits"]=g.plan.refits;
        info["materialUploads"]=g.plan.materialUploads;
        info["waitMs"]=g.plan.waitMs;
        info["readbackMs"]=g.plan.readbackMs;
        info["transfer"]=g.cfg.transfer;
        info["uploadMs"]=g.plan.uploadMs;
        info["transferBytes"]=g.plan.transferBytes;
        info["geometryUpdates"]=g.updates;
        info["dispatches"]=g.dispatches;
        info["cacheHits"]=g.hits;
        return info;
    });
}
} // namespace rayImage
