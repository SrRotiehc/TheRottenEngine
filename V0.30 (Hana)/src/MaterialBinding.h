#pragma once
// Override maps per instance. Keep the original batches and their GL handles
// intact so clones can share the mesh and restore the imported materials.
void setMap(Model_set& state,py::handle value,bool normal){
    if(!state.mesh)throw std::runtime_error("TRE cannot change an unloaded model.");
    auto source=value.is_none()?std::shared_ptr<Canvas>{}:textureSource(value,true);
    if(normal){
        state.overrideNormal=!value.is_none();
        state.normalOverride=std::move(source);
    }else{
        state.overrideDiffuse=!value.is_none();
        state.diffuseOverride=std::move(source);
        state.mapRevision=++nextRevision;
    }
}

float modelOpacity(float value){
    if(!(value>=0 && value<=1))throw py::value_error("TRE opacity must be in [0,1].");
    return value;
}

void bindMaterials(py::class_<Model>& cls){
    cls.def("reflectivity",[](Model& m,float value){
            if(!(value==-1 || (value>=0 && value<=1)))
                throw py::value_error("TRE reflectivity must be in [0,1], or -1 for the scene default.");
            m.data.reflectivity=value;
        },py::arg("value"))
       .def("reflectivity",[](Model& m){return m.data.reflectivity;})
       .def("texture",[](Model& m,py::handle value){setMap(m.data,value,false);},py::arg("source").none())
       .def("normalMap",[](Model& m,py::handle value){setMap(m.data,value,true);},py::arg("source").none())
       .def("opacity",[](Model& m){return m.data.opacity;})
       .def("opacity",[](Model& m,float value){m.data.opacity=modelOpacity(value);},py::arg("value"))
       .def("material",[](Model& m,py::handle texture,py::handle normalMap,std::optional<Color> color,
                           std::optional<float> opacity,std::optional<bool> lit,std::optional<bool> castShadow,
                           std::optional<bool> receiveShadow,std::optional<bool> smooth,std::optional<bool> transparent,
                           std::optional<float> specular,std::optional<float> shininess,std::optional<float> emission){
            if(!m.data.mesh)throw std::runtime_error("TRE cannot change an unloaded model.");
            auto next=m.data;
            if(color)next.color=checkColor(*color);
            if(opacity)next.opacity=modelOpacity(*opacity);
            if(lit)next.lit=*lit;
            if(castShadow)next.castShadow=*castShadow;
            if(receiveShadow)next.receiveShadow=*receiveShadow;
            if(smooth)next.smooth=*smooth;
            if(transparent)next.transparent=*transparent;
            if(specular)next.specular=*specular;
            if(shininess)next.shininess=*shininess;
            if(emission)next.emission=*emission;
            if(!((next.specular==-1 || next.specular>=0) && std::isfinite(next.specular) &&
                 (next.shininess==-1 || next.shininess>0) && std::isfinite(next.shininess) &&
                 next.emission>=0 && std::isfinite(next.emission)))
                throw py::value_error("TRE material expects finite specular and emission >= 0, shininess > 0 or -1 for global specular/shine.");
            if(!texture.is_none())setMap(next,texture,false);
            if(!normalMap.is_none())setMap(next,normalMap,true);
            m.data=std::move(next);
       },py::kw_only(),py::arg("texture").none()=py::none(),py::arg("normalMap").none()=py::none(),
         py::arg("color")=py::none(),py::arg("opacity")=py::none(),py::arg("lit")=py::none(),
         py::arg("castShadow")=py::none(),py::arg("receiveShadow")=py::none(),py::arg("smooth")=py::none(),
         py::arg("transparent")=py::none(),py::arg("specular")=py::none(),py::arg("shininess")=py::none(),
         py::arg("emission")=py::none());
}
