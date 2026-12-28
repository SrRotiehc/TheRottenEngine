#pragma once
void bindRenderControls(py::module_& mod,py::class_<Model>& cls,py::class_<Camera>& camera){
    cls.def("renderDistance",[](Model& m,double d){
        if(!(d>=0))throw py::value_error("Expected nonnegative distance");
        m.data.distanceLimit=d;
    },py::arg("distance"))
    .def("shadowDistance",[](Model& m,double d){
        if(!(d>=0))throw py::value_error("Expected nonnegative distance");
        m.data.shadowLimit=d;
    },py::arg("distance"))
    .def("shadowQuality",[](Model& m,int q){
        if(q< -1 || q>2)throw py::value_error("Shadow filter must be -1, 0, 1 or 2.");
        m.data.shadowQuality=q;
    },py::arg("quality"))
    .def("occlusionCulling",[](Model& m,bool on){
        m.data.occlusion=on?std::make_shared<metrics::Occlusion>():nullptr;
    },py::arg("on")=true)
    .def("alphaMode",[](Model& m,std::string mode,float cutoff){
        if(!(cutoff>=0 && cutoff<=1) || (mode!="opaque" && mode!="blend" && mode!="additive" && mode!="cutout"))
            throw py::value_error("Expected opaque, cutout, blend or additive and threshold in [0,1]");
        m.data.transparent=mode!="opaque";
        m.data.blend=mode=="blend";
        m.data.additive=mode=="additive";
        m.data.cutoff=mode=="cutout"?std::nextafter(cutoff,0.f):-1;
    },py::arg("mode"),py::arg("threshold")=.5f)
    .def("billboard",[](Model& m,bool on){m.data.facingMode=on;},py::arg("on")=true)
    .def("billboard",[](Model& m,const std::string& mode){
        if(mode=="camera")m.data.facingMode=1;
        else if(mode=="vertical")m.data.facingMode=2;
        else if(mode=="screen")m.data.facingMode=3;
        else throw py::value_error("Billboard mode must be camera, vertical or screen");
    },py::arg("mode"))
    .def("layer",[](Model& m,const std::string& layer){
        if(layer!="world")throw py::value_error("Models use the world layer.");
        m.data.ordered=true;
    },py::arg("name"))
    .def("_addLOD",[](Model& m,double distance,Model& other){
        requireCopySource(m);requireCopySource(other);
        if(!(distance>0 && std::isfinite(distance)) || other.player)
            throw py::value_error("Use positive LOD distance and static replacement.");
        if(!m.data.lods)m.data.lods=std::make_shared<LodList>();
        else if(!m.data.lods.unique())m.data.lods=std::make_shared<LodList>(*m.data.lods);
        auto& items=m.data.lods->levels;
        auto copy=other.data;
        copy.lods.reset();
        items.emplace_back(distance,copy);
        std::stable_sort(items.begin(),items.end(),[](const auto& a,const auto& b){return a.first<b.first;});
    });
    camera.def("isVisible",[](Camera& c,Model& m){
        requireCopySource(m); c.follow();
        if(c.dirty)applyProjection();
        auto vp=g_proj*matRotZView(c.roll)*matRotX(c.pitch)*matRotY(c.yaw);
        auto pose=m.data;
        for(int i=0;i<3;i++)pose.pos[i]-=c.pos[i];
        pose.pos[0]-=cameraShake[0];
        pose.pos[1]-=cameraShake[1];
        if(std::hypot(pose.pos[0],pose.pos[1],pose.pos[2])>pose.distanceLimit)return false;
        auto axes=pose.axes();
        Mat4 matrix;
        for(int i=0;i<3;i++)for(int j=0;j<3;j++)matrix.m[4*i+j]=axes[i][j]*pose.scale[i];
        ClipMatrix clip;
        DrawBasis::projectAxes(clip,vp,matrix);
        DrawBasis::projectPosition(clip,vp,pose.pos);
        return inVolume(clip,pose.skin?pose.skin->bounds:pose.mesh->bounds);
    },py::arg("model"));
    mod.def("_light",[](std::string key,V3 value){
        finiteValues(value);
        auto cfg=lighting;
        double x=value[0];
        if(key=="direction"){
            value=unitVector(value,1);
            for(int i=0;i<3;i++)cfg.direction[i]=float(value[i]);
            if(cfg.direction==lighting.direction)return;
        }else if(key=="sun" || key=="sky" || key=="ground"){
            checkColor(value);
            auto& rgb=key=="sun"?cfg.sun:(key=="sky"?cfg.sky:cfg.ground);
            for(int i=0;i<3;++i)rgb[i]=float(value[i]);
        }else if(x<0)throw py::value_error("Expected a nonnegative light value.");
        else if(key=="exposure" && x<=16)cfg.exposure=float(x);
        else if(key=="strength" && x<=1)cfg.strength=float(x);
        else if(key=="shadows" && x<=1)cfg.shadows=x!=0;
        else if(key=="shininess" && x>=1 && x<=512)cfg.shininess=float(x);
        else if(key=="intensity" && x<=32)cfg.intensity=float(x);
        else if(key=="ambient" && x<=8)cfg.ambient=float(x);
        else if(key=="specular" && x<=8)cfg.specular=float(x);
        else if(key=="indirect" && x<=4)cfg.indirect=float(x);
        else throw py::value_error("Unsupported lighting parameter or value out of range");
        configureLighting(cfg);
    });
    mod.def("_defaultCast",[](bool on){defaultCast=on;});
    mod.def("_defaultAlpha",[](std::optional<bool> on){defaultAlpha=on;},py::arg("on").none());
    mod.def("setMaterialSorting",[](bool on){sortMaterials=on;},py::arg("on"));
}
