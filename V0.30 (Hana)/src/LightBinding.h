#pragma once
void LocalLights::collect(const Camera& camera,const Mat4& projection,const Mat4& vp,bool buildTiles){
    count=0;tiled=false;
    if(lightSources.empty() || !lightLimit){stats.objectLights=0;return;}
    MeasureStage timer{stats.lightingMs};
    std::array<double,capacity> scores{};
    struct Box {int x0=0,y0=0,x1=7,y1=7;};
    std::array<Box,capacity> boxes;
    int eligible=0;
    const auto& m=vp.m;
    const auto project=[&](int row,const phys::Vec& p){
        return p[0]*m[row]+p[1]*m[4+row]+p[2]*m[8+row];
    };
    // Project a conservative bounding box. Near-plane intersections may
    // cover the whole screen, even if the center is behind the eye.
    const auto range=[](double v,double pad,double depth,double r,int& start,int& end){
        if(v-pad>depth+r || v+pad < -depth-r)return false;
        if(depth<=r)return true;
        double lo=(v-pad)/(v<pad?depth-r:depth+r);
        double hi=(v+pad)/(v<-pad?depth+r:depth-r);
        start=int(std::clamp(4*(lo+1)-.0001,0.,7.));
        end=int(std::clamp(4*(hi+1)+.0001,0.,7.));
        return true;
    };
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
        ++eligible;
        double depth=project(3,point),r=lamp.radius;
        if(depth-r>camera.renderDepth)continue;
        Box box;
        if(lightCulling && (depth+r<Camera::nearPlane ||
            !range(project(0,point),r*projection.m[0],depth,r,box.x0,box.x1) ||
            !range(project(1,point),r*projection.m[5],depth,r,box.y0,box.y1)))continue;
        double distance2=point[0]*point[0]+point[1]*point[1]+point[2]*point[2];
        double brightness=*std::max_element(lamp.color.begin(),lamp.color.end())*lamp.intensity;
        double score=lightCulling?brightness*r*r/(r*r+distance2):1./(1.+distance2);
        if(score<=0)continue;
        int index=count;
        if(count==lightLimit){
            index=int(std::min_element(scores.begin(),scores.begin()+count)-scores.begin());
            if(score<=scores[index])continue;
        }else ++count;
        scores[index]=score;
        boxes[index]=box;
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
    stats.culledLights+=eligible-count;
    if(!buildTiles || !lightCulling || count<2)return;
    for(int i=0;i<count;++i){
        auto& b=boxes[i];
        if(b.x0 || b.y0 || b.x1<7 || b.y1<7)tiled=true;
    }
    if(!tiled)return;
    tiles.fill(0);
    for(int i=0;i<count;++i){
        const auto& b=boxes[i];
        for(int y=b.y0;y<=b.y1;++y)for(int x=b.x0;x<=b.x1;++x)
            tiles[(y*8+x)*2+i/16]+=float(1u<<(i%16));
    }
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
