#pragma once
// Consume the normal 3D submission queue before HUD composition. Retain only
// numeric scene keys, never Models or their Python owners.
namespace rayImage {
struct Config {
    std::optional<int> width,height;
    int bounces=1;
    double mirror=.2;
    std::string backend="auto";
};
struct ObjectKey {
    std::uint64_t mesh,material;
    phys::Transform pose;
    Color color;
    double mirror;
    float opacity;
    bool lit,casts,receives;
    bool operator==(const ObjectKey& o) const {
        return mesh==o.mesh && material==o.material && pose.pos==o.pose.pos &&
            pose.rot==o.pose.rot && pose.scale==o.pose.scale && color==o.color &&
            mirror==o.mirror && opacity==o.opacity && lit==o.lit &&
            casts==o.casts && receives==o.receives;
    }
};
struct Global {
    Config cfg;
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

inline const char* unsupported(){
    if(g_wireframe)return "wireframe";
    if(scene.size()>rt::maxModels)return "model limit";
    std::size_t vertices=0,triangles=0;
    for(const auto& q:scene){
        const auto& m=q.model;
        if(q.stream || m.skin)return "instance stream or skin";
        if(m.distanceLimit<0)return "shadow-only distance range";
        if(m.source() || m.normalOverride)return "texture or normal map";
        if(m.additive || (m.blend && m.opacity>=1) || m.cutoff>=0 || m.emission!=0 ||
           m.specular>=0 || m.shininess>=0 || m.facingMode || m.lods)return "raster material or LOD";
        for(const auto& b:m.material->batches)
            if((!m.overrideDiffuse && b.texture) || (!m.overrideNormal && b.normalMap))return "material map";
        vertices+=m.mesh->vertexCount;
        triangles+=m.mesh->indexCount/3;
        if(vertices>rt::maxVertices || triangles>rt::maxTriangles)return "geometry limit";
    }
    return nullptr;
}

inline void syncGeometry(const phys::Vec& eye){
    auto& g=current;
    bool rebase=!g.revision;
    for(int i=0;i<3;++i)rebase|=std::abs(eye[i]-g.anchor[i])>4096;
    if(rebase)g.anchor=eye;
    bool dirty=rebase || g.objects.size()!=scene.size();
    std::size_t vertices=0,faces=0;
    g.objects.resize(scene.size());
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
        shifted|=key.mesh!=g.objects[i].mesh;
        if(shifted || !(key==g.objects[i])){
            dirty=true;
            auto copy=m;
            copy.color=color;
            appendModel(copy,g.anchor,key.mirror,g.triangles,vertices,faces);
            g.objects[i]=key;
            ++g.updates;
        }else{
            vertices+=m.mesh->vertexCount;
            faces+=m.mesh->indexCount/3;
        }
    }
    if(dirty){
        g.triangles.resize(faces);
        g.revision=++nextRevision;
        g.image.reset();
    }
}

inline bool drawGlobal(){
    auto& g=current;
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
        rayGpu::render(g.triangles,camera,s,&g.image,g.revision,g.cfg.backend,g.backend,g.device);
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
                            std::optional<int> height,int bounces,double reflectivity){
        checkTextureThread();
        requireWindowView("setRayTracing()");
        checkBackend(backend);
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
           cfg.bounces==bounces && cfg.mirror==reflectivity && cfg.backend==backend)))return;
        if(!scene.empty())throw py::value_error("Set ray tracing before drawing the 3D scene.");
        if(!enabled){resetGlobal();return;}
        if(cfg.backend!=backend){
            current.image.reset();
            current.backend.clear();
            current.device.clear();
        }
        cfg={width,height,bounces,reflectivity,backend};
        globalEnabled=true;
    },py::arg("enabled")=true,py::kw_only(),py::arg("backend")="auto",
       py::arg("width").none()=py::none(),py::arg("height").none()=py::none(),
       py::arg("bounces")=1,py::arg("reflectivity")=.2);
    m.def("rayTracingInfo",[](){
        const auto& g=current;
        py::dict info;
        info["enabled"]=globalEnabled;
        info["backend"]=g.fallback.empty()?g.backend:std::string("raster");
        info["device"]=g.device;
        info["fallback"]=g.fallback;
        info["width"]=g.image && g.fallback.empty()?g.settings.width:0;
        info["height"]=g.image && g.fallback.empty()?g.settings.height:0;
        info["geometryUpdates"]=g.updates;
        info["dispatches"]=g.dispatches;
        info["cacheHits"]=g.hits;
        return info;
    });
}
} // namespace rayImage
