#pragma once
void LocalLights::collect(const Camera& camera){
    count=0;
    std::array<double,capacity> distances{};
    auto keep=lightSources.begin();
    for(auto it=lightSources.begin();it!=lightSources.end();++it){
        auto src=it->lock();
        if(!src || !src->lamp || !src->data.mesh)continue;
        *keep++=*it;
        const auto& lamp=*src->lamp;
        if(!lamp.enabled || !lamp.intensity)continue;
        src->follow(0,&camera);
        // Offsets are local, in world units. Preserve precision before casting.
        auto point=src->data.toWorld(lamp.offset);
        for(int j=0;j<3;j++)point[j]+=src->data.pos[j]-camera.pos[j];
        double distance=std::hypot(point[0],point[1],point[2]);
        if(distance>camera.renderDepth+lamp.radius)continue;
        int index=count;
        if(count==capacity){
            index=int(std::max_element(distances.begin(),distances.end())-distances.begin());
            if(distance>=distances[index])continue;
        }else ++count;
        distances[index]=distance;
        auto direction=src->data.toWorld({0,0,-1});
        for(int j=0;j<3;j++){
            positions[index][j]=float(point[j]);
            powers[index][j]=float(lamp.color[j]/255.*lamp.intensity);
            axes[index][j]=float(direction[j]);
        }
        positions[index][3]=1.f/(lamp.radius*lamp.radius);
        powers[index][3]=lamp.angle==180?-2.f:float(std::cos(lamp.angle*pi_val/180.));
        axes[index][3]=float(std::cos(lamp.angle*.8*pi_val/180.));
    }
    lightSources.erase(keep,lightSources.end());
    stats.objectLights=count;
}

void forgetLight(Model& model){
    if(!model.lamp)return;
    model.lamp.reset();
    lightSources.erase(std::remove_if(lightSources.begin(),lightSources.end(),[&](auto& w){
        auto source=w.lock();
        return !source || source.get()==&model;
    }),lightSources.end());
}

void bindLights(py::class_<Model>& cls){
    cls.def("light",[](Model& model,bool on){
        requireCopySource(model);
        if(!model.lamp){
            if(!on)return;
            lightSources.push_back(model.shared_from_this());
            model.lamp.emplace();
        }
        model.lamp->enabled=on;
    },py::arg("on"))
    .def("light",[](Model& model,std::optional<Color> rgb,std::optional<float> power,
                    std::optional<float> radius,std::optional<phys::Vec> offset,std::optional<float> angle){
        requireCopySource(model);
        ObjectLight next=model.lamp.value_or(ObjectLight{});
        if(rgb)next.color=checkColor(*rgb);
        if(power)next.intensity=*power;
        if(radius)next.radius=*radius;
        if(offset)next.offset=finiteValues(*offset,"light offset");
        if(angle)next.angle=*angle;
        if(!(next.intensity>=0 && std::isfinite(next.intensity) && next.radius>=.0001f &&
             next.radius<=1.e15f && next.angle>=.1f && next.angle<=180))
            throw py::value_error("TRE light requires finite nonnegative intensity, radius in [0.0001,1e15] and angle in [0.1,180].");
        next.enabled=true;
        if(!model.lamp)lightSources.push_back(model.shared_from_this());
        model.lamp=next;
    },py::arg("color")=py::none(),py::arg("intensity")=py::none(),py::arg("radius")=py::none(),
       py::arg("offset")=py::none(),py::arg("angle")=py::none())
    .def("hasLight",[](const Model& model){return model.lamp && model.lamp->enabled;})
    .def("removeLight",&forgetLight);
}
